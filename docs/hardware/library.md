# Hardware library

Open **System → Hardware 3D** in a running SO-101 dashboard. Choose the stock
follower, the stock wrist with the D405 S1 cradle, or the follower with the
Norma pgripper. Use the parts outline to select, focus or isolate a component.
The Norma walkthrough moves from the stock tool removal through the new
gripper assembly and pre-power checks. The viewport uses static CAD poses.

## Where files go

| Folder | Contents |
| --- | --- |
| [hardware library](../../frontend/public/assets/hardware-library/) | Dashboard asset entry point. The UI loads it under `/assets/hardware-library/`. |
| [hardware/library/models](../../hardware/library/models/) | Canonical STL display meshes. The dashboard links to this directory and describes the parts in the [parts index](../../frontend/public/assets/hardware-library/parts.json). |
| [guides](../../frontend/public/assets/hardware-library/guides/) | Bench diagrams and cropped illustrations from the pinned Norma assembly manual. |
| [prints](../../frontend/public/assets/hardware-library/prints/) | Selected Bambu projects for slicing. |
| [hardware](../../hardware/) | Editable CAD, mechanical work, and candidate revisions. |

Update the mechanical source first, then refresh the library's model and
matching print project together. Use the printable `.3mf` downloads for
Bambu Studio. Vite copies the library into the dashboard build, so the models
and print plates are served from the dashboard's own address.

| Print project | Source |
| --- | --- |
| Norma seven-part plate and single replacement jaw | `hardware/follower-vision-gripper-v1/derived/norma-d405/print/` |
| D405 S1 cradle and cap, X2D PETG | `hardware/follower-vision-gripper-v1/derived/stock-wrist-d405-snap-r1/` |
| D405 S2 snug cradle and cap or tighter cap only, X2D PETG | [S2 design and print files](../../hardware/follower-vision-gripper-v1/derived/stock-wrist-d405-snap-r2/) |

Stock arm meshes are pose exports from the vendored RobotStudio SO-101
model. The Norma meshes are pose exports of the reference assembly pinned at
`6b494f77fac366a878ae71222458b196f8400dee`. Inspect the matching
[license files](../../frontend/public/assets/hardware-library/licenses/) and
the [Norma installation instructions](norma-gripper-install.md) for hardware
and fastener details.
