/*
 * Headless EGL + OpenGL ES 3.0 2D Manhwa Recap Compositor (libgpu_vse.so)
 * Renders Blender-VSE-equivalent 2D layered panels, Gaussian-blurred backgrounds,
 * drop shadows (VSE_AinzCard / VSE_InactiveMono), additive FX, and outputs
 * BT.709 NV12 frames (or RGBA frames for visual QA).
 *
 * Build:
 *   gcc -O3 -shared -fPIC gpu_vse_renderer.c -o libgpu_vse.so -lEGL -lGLESv2 -lm
 */

#define EGL_EGLEXT_PROTOTYPES
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES3/gl3.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define BG_CACHE_SLOTS 12

typedef struct {
    GLuint tex;
    GLuint fbo;
    uint32_t src_tex;
    float sx, sy, ox, oy, rot, mult, bx, by;
    uint64_t stamp;
    int valid;
} BgCacheSlot;

typedef struct {
    int w, h;
    int half_w, half_h;
    int bg_w, bg_h;

    EGLDisplay dpy;
    EGLContext ctx;
    EGLSurface surf;

    GLuint vao;
    GLuint vbo;

    /* Programs */
    GLuint prog_quad;
    GLuint prog_blur;
    GLuint prog_comp_card;
    GLuint prog_nv12;

    /* Main 1920x1080 RGBA8 */
    GLuint main_tex, main_fbo;
    /* Card scratch 1920x1080 RGBA8 */
    GLuint card_tex, card_fbo;
    /* Half-res shadow blur ping-pong 960x540 */
    GLuint half_tex[2], half_fbo[2];
    /* Quarter-res BG blur ping-pong 480x270 */
    GLuint bg_tex[2], bg_fbo[2];
    /* Cached blurred BGs */
    BgCacheSlot bg_cache[BG_CACHE_SLOTS];
    uint64_t bg_clock;

    /* NV12 output target: w x (h * 3 / 2) GL_R8 */
    GLuint nv12_tex, nv12_fbo;

    char renderer_str[256];
    char vendor_str[128];
} GpuCtx;

static GpuCtx G;
static int G_inited = 0;

/* --- Shaders --- */

static const char *VS_QUAD =
    "#version 300 es\n"
    "layout(location=0) in vec2 aPos;\n"
    "layout(location=1) in vec2 aUv;\n"
    "uniform vec2 uCanvas;\n"
    "uniform vec2 uImgSize;\n"
    "uniform vec2 uScale;\n"
    "uniform vec2 uOffset;\n"
    "uniform float uRot;\n"
    "out vec2 vUv;\n"
    "void main() {\n"
    "  vec2 p = aPos * (uImgSize * 0.5 * uScale);\n"
    "  float c = cos(uRot), s = sin(uRot);\n"
    "  vec2 r = vec2(p.x * c - p.y * s, p.x * s + p.y * c) + uOffset;\n"
    "  gl_Position = vec4(r.x / (uCanvas.x * 0.5), r.y / (uCanvas.y * 0.5), 0.0, 1.0);\n"
    "  vUv = aUv;\n"
    "}\n";

static const char *VS_FULL =
    "#version 300 es\n"
    "layout(location=0) in vec2 aPos;\n"
    "layout(location=1) in vec2 aUv;\n"
    "out vec2 vUv;\n"
    "void main() {\n"
    "  gl_Position = vec4(aPos, 0.0, 1.0);\n"
    "  vUv = aUv;\n"
    "}\n";

static const char *FS_QUAD =
    "#version 300 es\n"
    "precision highp float;\n"
    "in vec2 vUv;\n"
    "uniform sampler2D uTex;\n"
    "uniform float uAlpha;\n"
    "uniform float uMult;\n"
    "uniform int uFlipY;\n"
    "out vec4 FragColor;\n"
    "void main() {\n"
    "  vec2 uv = uFlipY != 0 ? vec2(vUv.x, 1.0 - vUv.y) : vUv;\n"
    "  vec4 c = texture(uTex, uv);\n"
    "  FragColor = vec4(c.rgb * uMult, c.a * uAlpha);\n"
    "}\n";

static const char *FS_BLUR =
    "#version 300 es\n"
    "precision highp float;\n"
    "in vec2 vUv;\n"
    "uniform sampler2D uTex;\n"
    "uniform vec2 uDir;\n"     /* (1/w, 0) or (0, 1/h) */
    "uniform float uSigma;\n"
    "uniform int uRadius;\n"
    "uniform int uAlphaOnly;\n"
    "out vec4 FragColor;\n"
    "void main() {\n"
    "  float s2 = 2.0 * max(0.01, uSigma * uSigma);\n"
    "  vec4 sum = vec4(0.0);\n"
    "  float wsum = 0.0;\n"
    "  for (int i = -uRadius; i <= uRadius; ++i) {\n"
    "    float fi = float(i);\n"
    "    float w = exp(-(fi * fi) / s2);\n"
    "    vec2 uv = vUv + uDir * fi;\n"
    "    if (uAlphaOnly != 0) {\n"
    "      if (uv.x >= 0.0 && uv.x <= 1.0 && uv.y >= 0.0 && uv.y <= 1.0) {\n"
    "        sum.a += texture(uTex, uv).a * w;\n"
    "      }\n"
    "    } else {\n"
    "      vec2 cuv = clamp(uv, vec2(0.0), vec2(1.0));\n"
    "      sum += texture(uTex, cuv) * w;\n"
    "    }\n"
    "    wsum += w;\n"
    "  }\n"
    "  if (uAlphaOnly != 0) {\n"
    "    FragColor = vec4(0.0, 0.0, 0.0, sum.a / wsum);\n"
    "  } else {\n"
    "    FragColor = sum / wsum;\n"
    "  }\n"
    "}\n";

/*
 * Composite card_tex + blurred shadow (half_tex) onto main_fbo in ONE premultiplied pass.
 * Both card_tex and half_tex are FBO textures in Y-up coords, so v=1 is top in FBO (flip not needed).
 */
static const char *FS_COMP_CARD =
    "#version 300 es\n"
    "precision highp float;\n"
    "in vec2 vUv;\n"
    "uniform sampler2D uCardTex;\n"
    "uniform sampler2D uShadowTex;\n"
    "uniform vec2 uCanvas;\n"
    "uniform vec2 uShadowShiftPx;\n" /* (0, -12) in Y-up px */
    "uniform float uShadowOpacity;\n"
    "uniform int uDesat;\n"
    "uniform float uDesatValue;\n"
    "uniform float uAlpha;\n"
    "out vec4 FragColor;\n"
    "vec3 srgb_to_lin(vec3 c) {\n"
    "  return mix(c / 12.92, pow((c + 0.055) / 1.055, vec3(2.4)), step(0.04045, c));\n"
    "}\n"
    "vec3 lin_to_srgb(vec3 c) {\n"
    "  vec3 cl = clamp(c, 0.0, 1.0);\n"
    "  return mix(cl * 12.92, 1.055 * pow(cl, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, cl));\n"
    "}\n"
    "void main() {\n"
    "  vec2 fboUv = vec2(vUv.x, 1.0 - vUv.y);\n"
    "  vec4 card = texture(uCardTex, fboUv);\n"
    "  vec2 shUv = fboUv - (uShadowShiftPx / uCanvas);\n"
    "  float sh_a = 0.0;\n"
    "  if (shUv.x >= 0.0 && shUv.x <= 1.0 && shUv.y >= 0.0 && shUv.y <= 1.0) {\n"
    "    sh_a = texture(uShadowTex, shUv).a * uShadowOpacity;\n"
    "  }\n"
    "  vec3 rgb = card.rgb;\n"
    "  if (uDesat != 0) {\n"
    "    vec3 lin = srgb_to_lin(rgb);\n"
    "    float v = max(lin.r, max(lin.g, lin.b)) * uDesatValue;\n"
    "    rgb = lin_to_srgb(vec3(v));\n"
    "  }\n"
    "  float out_a = (card.a + sh_a * (1.0 - card.a)) * uAlpha;\n"
    "  vec3 out_premul = rgb * (card.a * uAlpha);\n"
    "  FragColor = vec4(out_premul, out_a);\n"
    "}\n";

/*
 * Convert main_tex (Y-up FBO, 1920x1080) -> BT.709 NV12 inside 1920x1620 GL_R8 FBO.
 * Remember glReadPixels(0,0,W,H*3/2) reads row 0 FIRST (at gl_FragCoord.y = 0.5).
 * So row y_buf in [0..H-1] corresponds to top-to-bottom video Y plane, i.e., main_tex uv.y = 1.0 - y_buf/H.
 * Row y_buf in [H..H*3/2-1] corresponds to top-to-bottom interleaved U,V plane.
 */
static const char *FS_NV12 =
    "#version 300 es\n"
    "precision highp float;\n"
    "uniform sampler2D uMainTex;\n"
    "uniform vec2 uSize;\n"
    "out float FragR;\n"
    "float rgb_to_y709(vec3 c) {\n"
    "  float y = 0.2126 * c.r + 0.7152 * c.g + 0.0722 * c.b;\n"
    "  return (16.0 + 219.0 * clamp(y, 0.0, 1.0)) / 255.0;\n"
    "}\n"
    "vec2 rgb_to_uv709(vec3 c) {\n"
    "  float u = -0.114572106 * c.r - 0.385427894 * c.g + 0.5 * c.b;\n"
    "  float v =  0.5 * c.r - 0.454152908 * c.g - 0.045847092 * c.b;\n"
    "  return (128.0 + 224.0 * clamp(vec2(u, v), -0.5, 0.5)) / 255.0;\n"
    "}\n"
    "void main() {\n"
    "  int x = int(gl_FragCoord.x);\n"
    "  int y = int(gl_FragCoord.y);\n"
    "  int W = int(uSize.x);\n"
    "  int H = int(uSize.y);\n"
    "  if (y < H) {\n"
    "    vec2 uv = vec2((float(x) + 0.5) / uSize.x, 1.0 - (float(y) + 0.5) / uSize.y);\n"
    "    vec3 rgb = texture(uMainTex, uv).rgb;\n"
    "    FragR = rgb_to_y709(rgb);\n"
    "  } else {\n"
    "    int cy = y - H;\n"
    "    int cx = (x / 2) * 2;\n"
    "    float u0 = (float(cx) + 1.0) / uSize.x;\n"
    "    float v0 = 1.0 - (float(cy * 2) + 1.0) / uSize.y;\n"
    "    vec3 rgb = texture(uMainTex, vec2(u0, v0)).rgb;\n"
    "    vec2 uv709 = rgb_to_uv709(rgb);\n"
    "    FragR = ((x & 1) == 0) ? uv709.x : uv709.y;\n"
    "  }\n"
    "}\n";

static GLuint compile_shader(GLenum type, const char *src) {
    GLuint s = glCreateShader(type);
    glShaderSource(s, 1, &src, NULL);
    glCompileShader(s);
    GLint ok = 0;
    glGetShaderiv(s, GL_COMPILE_STATUS, &ok);
    if (!ok) {
        char log[2048];
        glGetShaderInfoLog(s, sizeof(log), NULL, log);
        fprintf(stderr, "Shader compile error: %s\n", log);
        glDeleteShader(s);
        return 0;
    }
    return s;
}

static GLuint link_prog(const char *vs_src, const char *fs_src) {
    GLuint vs = compile_shader(GL_VERTEX_SHADER, vs_src);
    GLuint fs = compile_shader(GL_FRAGMENT_SHADER, fs_src);
    if (!vs || !fs) return 0;
    GLuint p = glCreateProgram();
    glAttachShader(p, vs);
    glAttachShader(p, fs);
    glLinkProgram(p);
    glDeleteShader(vs);
    glDeleteShader(fs);
    GLint ok = 0;
    glGetProgramiv(p, GL_LINK_STATUS, &ok);
    if (!ok) {
        char log[2048];
        glGetProgramInfoLog(p, sizeof(log), NULL, log);
        fprintf(stderr, "Program link error: %s\n", log);
        glDeleteProgram(p);
        return 0;
    }
    return p;
}

static int make_fbo(int w, int h, GLint internal_fmt, GLenum fmt, GLuint *out_tex, GLuint *out_fbo) {
    glGenTextures(1, out_tex);
    glBindTexture(GL_TEXTURE_2D, *out_tex);
    glTexImage2D(GL_TEXTURE_2D, 0, internal_fmt, w, h, 0, fmt, GL_UNSIGNED_BYTE, NULL);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    glGenFramebuffers(1, out_fbo);
    glBindFramebuffer(GL_FRAMEBUFFER, *out_fbo);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, *out_tex, 0);
    return glCheckFramebufferStatus(GL_FRAMEBUFFER) == GL_FRAMEBUFFER_COMPLETE;
}

static int init_egl(void) {
    PFNEGLQUERYDEVICESEXTPROC qDevs = (PFNEGLQUERYDEVICESEXTPROC)eglGetProcAddress("eglQueryDevicesEXT");
    PFNEGLGETPLATFORMDISPLAYEXTPROC getPlat = (PFNEGLGETPLATFORMDISPLAYEXTPROC)eglGetProcAddress("eglGetPlatformDisplayEXT");
    PFNEGLQUERYDEVICESTRINGEXTPROC qDevStr = (PFNEGLQUERYDEVICESTRINGEXTPROC)eglGetProcAddress("eglQueryDeviceStringEXT");

    EGLDisplay dpy = EGL_NO_DISPLAY;
    if (qDevs && getPlat) {
        EGLDeviceEXT devs[16];
        EGLint ndev = 0;
        if (qDevs(16, devs, &ndev) && ndev > 0) {
            /* Prefer DRM render node hardware device first */
            for (int pass = 0; pass < 2 && dpy == EGL_NO_DISPLAY; ++pass) {
                for (int i = 0; i < ndev; ++i) {
                    const char *drm = qDevStr ? qDevStr(devs[i], EGL_DRM_DEVICE_FILE_EXT) : NULL;
                    if (pass == 0 && (!drm || strstr(drm, "/dev/dri/") == NULL)) continue;
                    EGLDisplay cand = getPlat(EGL_PLATFORM_DEVICE_EXT, devs[i], NULL);
                    EGLint maj = 0, min = 0;
                    if (cand != EGL_NO_DISPLAY && eglInitialize(cand, &maj, &min)) {
                        dpy = cand;
                        break;
                    }
                }
            }
        }
    }
    if (dpy == EGL_NO_DISPLAY) {
        dpy = eglGetDisplay(EGL_DEFAULT_DISPLAY);
        EGLint maj = 0, min = 0;
        if (dpy == EGL_NO_DISPLAY || !eglInitialize(dpy, &maj, &min)) {
            return 0;
        }
    }
    if (!eglBindAPI(EGL_OPENGL_ES_API)) return 0;

    static const EGLint cfg_attr[] = {
        EGL_SURFACE_TYPE, EGL_PBUFFER_BIT,
        EGL_RENDERABLE_TYPE, EGL_OPENGL_ES3_BIT,
        EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8, EGL_ALPHA_SIZE, 8,
        EGL_NONE
    };
    EGLConfig cfg;
    EGLint ncfg = 0;
    if (!eglChooseConfig(dpy, cfg_attr, &cfg, 1, &ncfg) || ncfg == 0) return 0;

    static const EGLint ctx_attr[] = { EGL_CONTEXT_CLIENT_VERSION, 3, EGL_NONE };
    EGLContext ctx = eglCreateContext(dpy, cfg, EGL_NO_CONTEXT, ctx_attr);
    if (ctx == EGL_NO_CONTEXT) return 0;

    const char *exts = eglQueryString(dpy, EGL_EXTENSIONS);
    EGLSurface surf = EGL_NO_SURFACE;
    if (!exts || strstr(exts, "EGL_KHR_surfaceless_context") == NULL) {
        static const EGLint pb_attr[] = { EGL_WIDTH, 16, EGL_HEIGHT, 16, EGL_NONE };
        surf = eglCreatePbufferSurface(dpy, cfg, pb_attr);
    }
    if (!eglMakeCurrent(dpy, surf, surf, ctx)) return 0;

    G.dpy = dpy;
    G.ctx = ctx;
    G.surf = surf;
    return 1;
}

int gpu_init(int w, int h) {
    if (G_inited) return 1;
    memset(&G, 0, sizeof(G));
    G.w = w;
    G.h = h;
    G.half_w = w / 2;
    G.half_h = h / 2;
    G.bg_w = w / 4;
    G.bg_h = h / 4;

    if (!init_egl()) {
        fprintf(stderr, "gpu_init: EGL initialization failed\n");
        return 0;
    }

    const char *ren = (const char *)glGetString(GL_RENDERER);
    const char *ven = (const char *)glGetString(GL_VENDOR);
    snprintf(G.renderer_str, sizeof(G.renderer_str), "%s", ren ? ren : "unknown");
    snprintf(G.vendor_str, sizeof(G.vendor_str), "%s", ven ? ven : "unknown");

    glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
    glPixelStorei(GL_PACK_ALIGNMENT, 1);
    glDisable(GL_DEPTH_TEST);

    /* Quad geometry: pos=(-1..1), uv=(0..1) where pos=(+y) is top (uv.y=0) */
    static const float verts[] = {
        /* pos_x, pos_y,  u,   v */
        -1.0f,  1.0f,  0.0f, 0.0f,
        -1.0f, -1.0f,  0.0f, 1.0f,
         1.0f,  1.0f,  1.0f, 0.0f,
         1.0f, -1.0f,  1.0f, 1.0f,
    };
    glGenVertexArrays(1, &G.vao);
    glBindVertexArray(G.vao);
    glGenBuffers(1, &G.vbo);
    glBindBuffer(GL_ARRAY_BUFFER, G.vbo);
    glBufferData(GL_ARRAY_BUFFER, sizeof(verts), verts, GL_STATIC_DRAW);
    glEnableVertexAttribArray(0);
    glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 4 * sizeof(float), (void *)0);
    glEnableVertexAttribArray(1);
    glVertexAttribPointer(1, 2, GL_FLOAT, GL_FALSE, 4 * sizeof(float), (void *)(2 * sizeof(float)));

    G.prog_quad = link_prog(VS_QUAD, FS_QUAD);
    G.prog_blur = link_prog(VS_FULL, FS_BLUR);
    G.prog_comp_card = link_prog(VS_FULL, FS_COMP_CARD);
    G.prog_nv12 = link_prog(VS_FULL, FS_NV12);
    if (!G.prog_quad || !G.prog_blur || !G.prog_comp_card || !G.prog_nv12) return 0;

    if (!make_fbo(w, h, GL_RGBA8, GL_RGBA, &G.main_tex, &G.main_fbo)) return 0;
    if (!make_fbo(w, h, GL_RGBA8, GL_RGBA, &G.card_tex, &G.card_fbo)) return 0;
    for (int i = 0; i < 2; ++i) {
        if (!make_fbo(G.half_w, G.half_h, GL_RGBA8, GL_RGBA, &G.half_tex[i], &G.half_fbo[i])) return 0;
        if (!make_fbo(G.bg_w, G.bg_h, GL_RGBA8, GL_RGBA, &G.bg_tex[i], &G.bg_fbo[i])) return 0;
    }
    for (int i = 0; i < BG_CACHE_SLOTS; ++i) {
        if (!make_fbo(G.bg_w, G.bg_h, GL_RGBA8, GL_RGBA, &G.bg_cache[i].tex, &G.bg_cache[i].fbo)) return 0;
    }
    if (!make_fbo(w, (h * 3) / 2, GL_R8, GL_RED, &G.nv12_tex, &G.nv12_fbo)) return 0;

    G_inited = 1;
    return 1;
}

const char *gpu_renderer_name(void) {
    return G.renderer_str;
}

uint32_t gpu_upload_tex(const uint8_t *rgba, int w, int h) {
    GLuint tex = 0;
    glGenTextures(1, &tex);
    glBindTexture(GL_TEXTURE_2D, tex);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, rgba);
    glGenerateMipmap(GL_TEXTURE_2D);
    return (uint32_t)tex;
}

void gpu_delete_tex(uint32_t tex) {
    if (tex) {
        GLuint t = (GLuint)tex;
        glDeleteTextures(1, &t);
        for (int i = 0; i < BG_CACHE_SLOTS; ++i) {
            if (G.bg_cache[i].valid && G.bg_cache[i].src_tex == tex) {
                G.bg_cache[i].valid = 0;
            }
        }
    }
}

void gpu_begin_frame(void) {
    glBindFramebuffer(GL_FRAMEBUFFER, G.main_fbo);
    glViewport(0, 0, G.w, G.h);
    glDisable(GL_BLEND);
    glClearColor(0.0f, 0.0f, 0.0f, 1.0f);
    glClear(GL_COLOR_BUFFER_BIT);
}

static void set_blend_mode(int blend_mode) {
    if (blend_mode == 0) { /* REPLACE */
        glDisable(GL_BLEND);
    } else if (blend_mode == 1) { /* ALPHA_OVER */
        glEnable(GL_BLEND);
        glBlendFuncSeparate(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA, GL_ONE, GL_ONE_MINUS_SRC_ALPHA);
    } else if (blend_mode == 2) { /* ADD */
        glEnable(GL_BLEND);
        glBlendFuncSeparate(GL_SRC_ALPHA, GL_ONE, GL_ZERO, GL_ONE);
    } else if (blend_mode == 3) { /* PREMUL_OVER */
        glEnable(GL_BLEND);
        glBlendFuncSeparate(GL_ONE, GL_ONE_MINUS_SRC_ALPHA, GL_ONE, GL_ONE_MINUS_SRC_ALPHA);
    }
}

static void draw_quad(GLuint tex, int flip_y, float cw, float ch, float iw, float ih,
                      float sx, float sy, float ox, float oy, float rot, float alpha, float mult) {
    glUseProgram(G.prog_quad);
    glUniform2f(glGetUniformLocation(G.prog_quad, "uCanvas"), cw, ch);
    glUniform2f(glGetUniformLocation(G.prog_quad, "uImgSize"), iw, ih);
    glUniform2f(glGetUniformLocation(G.prog_quad, "uScale"), sx, sy);
    glUniform2f(glGetUniformLocation(G.prog_quad, "uOffset"), ox, oy);
    glUniform1f(glGetUniformLocation(G.prog_quad, "uRot"), rot);
    glUniform1f(glGetUniformLocation(G.prog_quad, "uAlpha"), alpha);
    glUniform1f(glGetUniformLocation(G.prog_quad, "uMult"), mult);
    glUniform1i(glGetUniformLocation(G.prog_quad, "uFlipY"), flip_y);
    glActiveTexture(GL_TEXTURE0);
    glBindTexture(GL_TEXTURE_2D, tex);
    glUniform1i(glGetUniformLocation(G.prog_quad, "uTex"), 0);
    glBindVertexArray(G.vao);
    glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
}

static void run_blur_pass(GLuint src_tex, GLuint dst_fbo, int w, int h,
                          float dx, float dy, float sigma, int radius, int alpha_only) {
    glBindFramebuffer(GL_FRAMEBUFFER, dst_fbo);
    glViewport(0, 0, w, h);
    glDisable(GL_BLEND);
    glUseProgram(G.prog_blur);
    glUniform2f(glGetUniformLocation(G.prog_blur, "uDir"), dx, dy);
    glUniform1f(glGetUniformLocation(G.prog_blur, "uSigma"), sigma);
    glUniform1i(glGetUniformLocation(G.prog_blur, "uRadius"), radius);
    glUniform1i(glGetUniformLocation(G.prog_blur, "uAlphaOnly"), alpha_only);
    glActiveTexture(GL_TEXTURE0);
    glBindTexture(GL_TEXTURE_2D, src_tex);
    glUniform1i(glGetUniformLocation(G.prog_blur, "uTex"), 0);
    glBindVertexArray(G.vao);
    glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
}

/*
 * mod_mode:
 *   0 = none (direct draw onto main_fbo)
 *   1 = VSE_AinzCard (shadow size=30, y=-12, opacity=0.5)
 *   2 = VSE_InactiveMono (HSV V=0.45 desat, shadow size=24, y=-10, opacity=0.5)
 * blend_mode:
 *   0 = REPLACE, 1 = ALPHA_OVER, 2 = ADD
 */
void gpu_draw_strip(uint32_t tex, int iw, int ih,
                    float sx, float sy, float ox, float oy, float rot,
                    float alpha, float mult, int blend_mode, int mod_mode) {
    if (alpha <= 0.0005f || !tex) return;
    if (mod_mode == 0) {
        glBindFramebuffer(GL_FRAMEBUFFER, G.main_fbo);
        glViewport(0, 0, G.w, G.h);
        if (blend_mode == 0 && alpha < 0.999f) {
            /* Clear black then blend */
            set_blend_mode(1);
        } else {
            set_blend_mode(blend_mode);
        }
        draw_quad((GLuint)tex, 0, (float)G.w, (float)G.h, (float)iw, (float)ih,
                  sx, sy, ox, oy, rot, alpha, mult);
        return;
    }

    /* 1. Render sharp card into card_fbo (opaque alpha of PNG at alpha=1.0) */
    glBindFramebuffer(GL_FRAMEBUFFER, G.card_fbo);
    glViewport(0, 0, G.w, G.h);
    glDisable(GL_BLEND);
    glClearColor(0.0f, 0.0f, 0.0f, 0.0f);
    glClear(GL_COLOR_BUFFER_BIT);
    draw_quad((GLuint)tex, 0, (float)G.w, (float)G.h, (float)iw, (float)ih,
              sx, sy, ox, oy, rot, 1.0f, mult);

    /* 2. Downsample card alpha into half_fbo[0] */
    glBindFramebuffer(GL_FRAMEBUFFER, G.half_fbo[0]);
    glViewport(0, 0, G.half_w, G.half_h);
    glDisable(GL_BLEND);
    glClearColor(0.0f, 0.0f, 0.0f, 0.0f);
    glClear(GL_COLOR_BUFFER_BIT);
    draw_quad(G.card_tex, 1, (float)G.w, (float)G.h, (float)G.w, (float)G.h,
              1.0f, 1.0f, 0.0f, 0.0f, 0.0f, 1.0f, 1.0f);

    /* 3. Separable Gaussian blur on alpha in half-res (960x540) */
    /* Blender Compositor Blur Size=30 -> sigma ~ 30 * 0.5 = 15px full-res -> 7.5px half-res */
    float blur_sz = (mod_mode == 1) ? 30.0f : 24.0f;
    float sigma_half = blur_sz * 0.25f;
    int radius = (int)ceilf(sigma_half * 2.8f);
    if (radius < 3) radius = 3;
    if (radius > 40) radius = 40;
    run_blur_pass(G.half_tex[0], G.half_fbo[1], G.half_w, G.half_h,
                  1.0f / (float)G.half_w, 0.0f, sigma_half, radius, 1);
    run_blur_pass(G.half_tex[1], G.half_fbo[0], G.half_w, G.half_h,
                  0.0f, 1.0f / (float)G.half_h, sigma_half, radius, 1);

    /* 4. Composite shadow + card in ONE premultiplied pass onto main_fbo */
    glBindFramebuffer(GL_FRAMEBUFFER, G.main_fbo);
    glViewport(0, 0, G.w, G.h);
    set_blend_mode(3);
    glUseProgram(G.prog_comp_card);
    glActiveTexture(GL_TEXTURE0);
    glBindTexture(GL_TEXTURE_2D, G.card_tex);
    glUniform1i(glGetUniformLocation(G.prog_comp_card, "uCardTex"), 0);
    glActiveTexture(GL_TEXTURE1);
    glBindTexture(GL_TEXTURE_2D, G.half_tex[0]);
    glUniform1i(glGetUniformLocation(G.prog_comp_card, "uShadowTex"), 1);
    glUniform2f(glGetUniformLocation(G.prog_comp_card, "uCanvas"), (float)G.w, (float)G.h);
    glUniform2f(glGetUniformLocation(G.prog_comp_card, "uShadowShiftPx"), 0.0f, (mod_mode == 1) ? -12.0f : -10.0f);
    glUniform1f(glGetUniformLocation(G.prog_comp_card, "uShadowOpacity"), 0.5f);
    glUniform1i(glGetUniformLocation(G.prog_comp_card, "uDesat"), (mod_mode == 2) ? 1 : 0);
    glUniform1f(glGetUniformLocation(G.prog_comp_card, "uDesatValue"), 0.45f);
    glUniform1f(glGetUniformLocation(G.prog_comp_card, "uAlpha"), alpha);
    glBindVertexArray(G.vao);
    glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
}

void gpu_draw_bg_blur(uint32_t tex, int iw, int ih,
                      float sx, float sy, float ox, float oy, float rot,
                      float alpha, float mult, float bx, float by, int blend_mode) {
    if (alpha <= 0.0005f || !tex) return;
    G.bg_clock++;

    /* Lookup BG cache */
    int hit = -1;
    int victim = 0;
    uint64_t oldest = UINT64_MAX;
    for (int i = 0; i < BG_CACHE_SLOTS; ++i) {
        BgCacheSlot *s = &G.bg_cache[i];
        if (s->valid && s->src_tex == tex &&
            fabsf(s->sx - sx) < 1e-4f && fabsf(s->sy - sy) < 1e-4f &&
            fabsf(s->ox - ox) < 1e-2f && fabsf(s->oy - oy) < 1e-2f &&
            fabsf(s->rot - rot) < 1e-4f && fabsf(s->mult - mult) < 1e-4f &&
            fabsf(s->bx - bx) < 0.1f && fabsf(s->by - by) < 0.1f) {
            hit = i;
            s->stamp = G.bg_clock;
            break;
        }
        if (!s->valid) {
            victim = i;
            oldest = 0;
        } else if (s->stamp < oldest) {
            oldest = s->stamp;
            victim = i;
        }
    }

    GLuint blurred_tex;
    if (hit >= 0) {
        blurred_tex = G.bg_cache[hit].tex;
    } else {
        BgCacheSlot *dst = &G.bg_cache[victim];
        /* Render scaled BG into bg_fbo[0] (480x270) */
        glBindFramebuffer(GL_FRAMEBUFFER, G.bg_fbo[0]);
        glViewport(0, 0, G.bg_w, G.bg_h);
        glDisable(GL_BLEND);
        glClearColor(0.0f, 0.0f, 0.0f, 1.0f);
        glClear(GL_COLOR_BUFFER_BIT);
        draw_quad((GLuint)tex, 0, (float)G.w, (float)G.h, (float)iw, (float)ih,
                  sx, sy, ox, oy, rot, 1.0f, mult);

        /* Blender VSE GaussianBlur size=128 in quarter-res (0.25x): sigma ~ 128 * 0.5 * 0.25 = 16px */
        float sx_q = bx * 0.125f;
        float sy_q = by * 0.125f;
        int rx = (int)ceilf(sx_q * 2.5f);
        int ry = (int)ceilf(sy_q * 2.5f);
        if (rx < 3) rx = 3;
        if (rx > 48) rx = 48;
        if (ry < 3) ry = 3;
        if (ry > 48) ry = 48;
        run_blur_pass(G.bg_tex[0], G.bg_fbo[1], G.bg_w, G.bg_h,
                      1.0f / (float)G.bg_w, 0.0f, sx_q, rx, 0);
        run_blur_pass(G.bg_tex[1], dst->fbo, G.bg_w, G.bg_h,
                      0.0f, 1.0f / (float)G.bg_h, sy_q, ry, 0);

        dst->valid = 1;
        dst->src_tex = tex;
        dst->sx = sx; dst->sy = sy; dst->ox = ox; dst->oy = oy;
        dst->rot = rot; dst->mult = mult; dst->bx = bx; dst->by = by;
        dst->stamp = G.bg_clock;
        blurred_tex = dst->tex;
    }

    /* Composite cached blurred BG onto main_fbo */
    glBindFramebuffer(GL_FRAMEBUFFER, G.main_fbo);
    glViewport(0, 0, G.w, G.h);
    set_blend_mode((blend_mode == 0 && alpha < 0.999f) ? 1 : blend_mode);
    draw_quad(blurred_tex, 1, (float)G.w, (float)G.h, (float)G.w, (float)G.h,
              1.0f, 1.0f, 0.0f, 0.0f, 0.0f, alpha, 1.0f);
}

void gpu_read_nv12(uint8_t *out_buf) {
    int nv12_h = (G.h * 3) / 2;
    glBindFramebuffer(GL_FRAMEBUFFER, G.nv12_fbo);
    glViewport(0, 0, G.w, nv12_h);
    glDisable(GL_BLEND);
    glUseProgram(G.prog_nv12);
    glActiveTexture(GL_TEXTURE0);
    glBindTexture(GL_TEXTURE_2D, G.main_tex);
    glUniform1i(glGetUniformLocation(G.prog_nv12, "uMainTex"), 0);
    glUniform2f(glGetUniformLocation(G.prog_nv12, "uSize"), (float)G.w, (float)G.h);
    glBindVertexArray(G.vao);
    glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
    glReadPixels(0, 0, G.w, nv12_h, GL_RED, GL_UNSIGNED_BYTE, out_buf);
}

void gpu_read_rgba(uint8_t *out_buf) {
    glBindFramebuffer(GL_FRAMEBUFFER, G.main_fbo);
    glReadPixels(0, 0, G.w, G.h, GL_RGBA, GL_UNSIGNED_BYTE, out_buf);
}

void gpu_shutdown(void) {
    if (!G_inited) return;
    if (G.dpy != EGL_NO_DISPLAY) {
        eglMakeCurrent(G.dpy, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
        if (G.ctx != EGL_NO_CONTEXT) eglDestroyContext(G.dpy, G.ctx);
        if (G.surf != EGL_NO_SURFACE) eglDestroySurface(G.dpy, G.surf);
        eglTerminate(G.dpy);
    }
    G_inited = 0;
}
