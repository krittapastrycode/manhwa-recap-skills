# [Blender VSE] Native Blender 5.3+ Compositing Guide (`1 PNG/Panel`, Zero Custom Plates)

> **Renderer Compatibility Note**: The implementation snippets below are specific to **`[Blender VSE]` (`5.3+`)**. Any other 2D compositor, NLE, or GPU pipeline (such as the **`manhwa-recap-render`** headless OpenGL ES + VAAPI/NVENC renderer or FFmpeg) that produces the same non-destructive 2D layout, Gaussian-blurred backdrop, drop shadow, monochrome history, FX, and audio sync is equally valid — especially for 5–12 hour / 100–200 chapter renders.

**NEVER** pre-bake `_soft.jpg` blurred background files or `_shadow.png` drop-shadow overlays onto disk. Store **one single clean cropped PNG per panel (`pXXX.png`)** and generate ambient blur, brightness control, and drop shadows non-destructively at render/composition time.

---

## 1. Channel Architecture (`1920x1080`, 25fps — `@ainzmanhwa` Kinetic Multi-Panel Engine + FX)

| Channel | Strip / Effect | Purpose |
|---|---|---|
| **`ch1`+`ch2` & `ch3`+`ch4`** | Alternating full-bleed `pXXX.png` (`cover * 1.18`, `color_multiply=0.52`) + `GAUSSIAN_BLUR` (`120px`, `REPLACE`) | Blurred active-panel mirror backdrop with smooth 10-frame crossfade |
| **`ch5`** | History panel N-2 with `VSE_InactiveMono` (`HueSat` `Saturation=0, Value=0.45` + shadow) | Leftmost monochrome slot in `conveyor_3_strip` cascades |
| **`ch6`** | History panel N-1 with `VSE_InactiveMono` (glides smoothly left or right/behind over 11f ease-out) | Monochrome continuity card for `conveyor_2_right`, `overlap_left`, `vertical_inset_slash` |
| **`ch7`** | **Active Full-Color Panel** (`VSE_AinzCard`: dark ambient drop shadow ONLY, zero colored border/glow), smooth 2-keyframe linear zoom & drift | Focal panel (`single_center`, `conveyor_2_right`, `conveyor_3_strip`, `overlap_left`, `floating_tilted`, `vertical_inset_slash`, `full_bleed`) |
| **`ch8`** | *(Keep strictly EMPTY — generic procedural particles banned)* | Zero procedural particle spam |
| **`ch9`** | Optional `_popout.png` or localized subject-masked FX (`eye_glint`, `slash_arc`, `magic_fire_glow`, `injury_pulse`) | Pixel-locked to `ch7` transform/rotation keyframes |
| **`ch10`** | In-story floating UI/System overlays ONLY | Extracted System/Chat windows (opening manhwa name/title/chapter cards banned on all series) |
| **`ch11`** | Narration VO (`.wav`, Kokoro `am_puck`) | Anchor audio track |
| **`ch12` / `ch13`** | Real Studio SFX (`.wav`) | Locked to `offset_f = 0` on panel cut-in frame |
| **`ch14` / `ch15`** | BGM bed (`.mp3` / `.wav`) | Single non-overlapping bed (`vol = 0.037`), 19f crossfades |

*(See [ainzmanhwa-kinetic-layout-guide.md](./ainzmanhwa-kinetic-layout-guide.md) for full 7-layout geometry, cubic ease-out entry curves, and continuous drift rules.)*

---

## 2. Creating the Shared `COMPOSITOR` Drop Shadow Modifier (Python Snippet)

Create **one** shared Compositor Node Group (`VSE_DropShadow`) in `bpy.data.node_groups` (type `'CompositorNodeTree'`), then attach it to every `ch3` Art strip with a single modifier call:

```python
import bpy

def ensure_drop_shadow_node_group(name="VSE_DropShadow", offset=(10.0, -14.0), blur=24.0, opacity=0.72):
    if name in bpy.data.node_groups:
        return bpy.data.node_groups[name]
    ng = bpy.data.node_groups.new(name=name, type="CompositorNodeTree")
    ng.interface.new_socket(name="Image", in_out="INPUT", socket_type="NodeSocketColor")
    ng.interface.new_socket(name="Image", in_out="OUTPUT", socket_type="NodeSocketColor")

    g_in = ng.nodes.new("NodeGroupInput")
    g_out = ng.nodes.new("NodeGroupOutput")

    # Convert input alpha to solid black shadow silhouette
    sep = ng.nodes.new("CompositorNodeSeparateColor")
    black_set = ng.nodes.new("CompositorNodeSetAlpha")
    black_set.inputs["Image"].default_value = (0.0, 0.0, 0.0, 1.0)
    ng.links.new(g_in.outputs["Image"], sep.inputs["Image"])
    ng.links.new(sep.outputs["Alpha"], black_set.inputs["Alpha"])

    # Offset + Blur shadow alpha
    trans = ng.nodes.new("CompositorNodeTranslate")
    trans.inputs["X"].default_value = offset[0]
    trans.inputs["Y"].default_value = offset[1]
    ng.links.new(black_set.outputs["Image"], trans.inputs["Image"])

    blur_n = ng.nodes.new("CompositorNodeBlur")
    blur_n.inputs["Size"].default_value = (blur, blur)
    blur_n.inputs["Extend Bounds"].default_value = True
    ng.links.new(trans.outputs["Image"], blur_n.inputs["Image"])

    # Attenuate shadow opacity via Alpha Over (shadow bottom, original art top)
    over = ng.nodes.new("CompositorNodeAlphaOver")
    over.inputs["Factor"].default_value = opacity
    ng.links.new(blur_n.outputs["Image"], over.inputs["Background"])
    ng.links.new(g_in.outputs["Image"], over.inputs["Foreground"])
    ng.links.new(over.outputs["Image"], g_out.inputs["Image"])
    return ng
```

*(Verified directly against Blender `5.3.0` Compositor API sockets; always render 1 still frame to visually confirm shadow spread & opacity.)*

---

## 3. Native Ambient Blur BG Setup (`ch1` + `ch2`)

```python
adj = se.strips.new_effect(name="BG_Adjust", type="ADJUSTMENT", channel=2, frame_start=1, length=total_frames)
bc = adj.modifiers.new(name="BG_Dim", type="BRIGHT_CONTRAST")
bc.bright = -32.0   # keeps vibrant colors (~0.55-0.65 luminance), avoids muddy near-black
bc.contrast = -5.0

blur = se.strips.new_effect(name="BG_Blur", type="GAUSSIAN_BLUR", channel=2, frame_start=1, length=total_frames, input1=adj)
blur.size_x = 45.0
blur.size_y = 45.0
```

---

## 4. Blender 5.3 Sharp-Preview Defaults (Bake Before Saving `.blend`)

Enable background prefetch and final frame caching with full `SCENE` resolution preview (`100%` crisp preview; users can lower `N -> View -> Proxy Render Size` to `50%` or `25%` if live playback lags on weaker hardware):

```python
se.use_prefetch = True
se.use_cache_final = True
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type == "SEQUENCE_EDITOR":
            for space in area.spaces:
                if space.type == "SEQUENCE_EDITOR" and space.view_type in {"PREVIEW", "SEQUENCER_PREVIEW"}:
                    space.proxy_render_size = "SCENE"
```
