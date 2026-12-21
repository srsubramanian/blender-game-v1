# Fern and the Fallen Star

A 5-page fairy storybook sample. Every illustration is a 3D scene built and rendered in Blender (EEVEE) from `build_storybook.py`.

- `index.html` is the page-turning viewer. Open it in a browser (arrow keys or tap to turn).
- `storybook.blend` has one scene per page (`cover`, `page1` to `page5`), each with its own camera.
- `pages/*.jpg` are the rendered pages used by the viewer.

Rebuild everything (headless, doesn't touch an open Blender window):

```bash
/Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python storybook/build_storybook.py
cd storybook/pages && for f in *.png; do sips -s format jpeg -s formatOptions 88 "$f" --out "${f%.png}.jpg"; done
```

Set `ONLY=page3` (comma-separated) to re-render just some pages.
