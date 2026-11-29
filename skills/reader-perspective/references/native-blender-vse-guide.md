# Native Blender 5.3+ VSE Pipeline (`1 PNG/Panel`, Zero Custom Plates)

**NEVER** pre-bake `_soft.jpg` blurred background files or `_shadow.png` drop-shadow overlays onto disk. Store **one single clean cropped PNG per panel (`pXXX.png`)** and generate ambient blur, brightness control, and drop shadows non-destructively inside Blender `5.3+` VSE.

---

## 1. Channel Architecture (`1920x1080`, 25fps)

| Channel | Strip / Effect | Purpose |
|---|---|---|
| **`ch1`** | Same `pXXX.png` scaled to cover `1920x1080` (`max(1920/w, 1080/h)`) | Full-bleed matching background source |
| **`ch2`** | Single timeline-long **`ADJUSTMENT`** strip + **`GAUSSIAN_BLUR`** effect strip (`size_x=45, size_y=45`) + **`BRIGHT_CONTRAST`** modifier | Smooth ambient blurred pillars (`~0.55–0.65` vibrant brightness, never murky black) |
| **`ch3`** | Same `pXXX.png` fitted cleanly inside `(1710, 966)`–`(1760, 1020)` with Ken Burns `1.00 -> 1.04` + **`COMPOSITOR`** Strip Modifier | Crisp foreground panel + real-time soft drop shadow |
| **`ch4`** | Optional `_popout.png` / subject-masked FX | Hero breakout or Tier 2/3 action focus |
| **`ch5` / `ch6`** | Floating UI windows | Extracted System/Chat/Alert boxes |
| **`ch11`** | Narration VO (`.wav`) | Anchor audio track |
| **`ch12` / `ch13`** | Real Studio SFX (`.wav`) | Locked to `offset_f = 0` on panel cut-in frame |
| **`ch14` / `ch15`** | BGM bed (`.mp3` / `.wav`) | Single non-overlapping bed (`vol = 0.037`), 19f crossfades |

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

## 4. Blender 5.3 Smooth-Preview Defaults (Bake Before Saving `.blend`)

Real-time `GAUSSIAN_BLUR` + `COMPOSITOR` `VSE_DropShadow` at full 1080p can drop live preview playback to 2–3 fps. Enable background prefetch caching and 25% Preview proxy scaling before saving the `.blend` (final 1080p render resolution stays `100%`):

```python
se.use_prefetch = True
se.use_cache_final = True
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type == "SEQUENCE_EDITOR":
            for space in area.spaces:
                if space.type == "SEQUENCE_EDITOR" and space.view_type in {"PREVIEW", "SEQUENCER_PREVIEW"}:
                    space.proxy_render_size = "PROXY_25"
```
