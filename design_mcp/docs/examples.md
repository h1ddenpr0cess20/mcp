# Usage Examples

Practical workflows for the Design MCP server. All sizes are in millimeters.

---

## Table of Contents

- [A Name Plate](#a-name-plate)
- [A Bracket with Screw Holes](#a-bracket-with-screw-holes)
- [A Project Box](#a-project-box)
- [An Action Figure Joint](#an-action-figure-joint)
- [A Vase or Cup](#a-vase-or-cup)
- [Fixing Up a Downloaded Model](#fixing-up-a-downloaded-model)
- [Sample Requests for an AI Assistant](#sample-requests-for-an-ai-assistant)

---

## A Name Plate

```
create_shape(name="plate", shape="box", width=100, depth=30, height=4, corner_radius=4)
create_text(name="label", text="WORKSHOP", size=12, height=1.5, z=4, bold=true)
combine_parts(name="sign", base="plate", others=["label"], operation="union")
add_hole(name="sign", diameter=3.4, x=-44, y=0, countersink_diameter=6.5)
add_hole(name="sign", diameter=3.4, x=44, y=0, countersink_diameter=6.5)
check_printability(names=["sign"])
export_design(names=["sign"], filename="workshop-sign")
```

The text goes at `z=4`, the plate's top (`max_mm[2]`). To engrave instead, put the text at `z=3` and use `operation="subtract"`. For two colors on an AMS, export the plate and the text as separate parts with `arrange=false`, so they stay stacked, then assign a filament to each object in Bambu Studio.

---

## A Bracket with Screw Holes

```
extrude_outline(name="bracket", points=[[0,0],[40,0],[40,4],[4,4],[4,30],[0,30]], height=20)
add_hole(name="bracket", diameter=4.4, x=24, y=2, z=10, axis="y")
add_hole(name="bracket", diameter=4.4, x=2, y=20, z=10, axis="x")
transform_part(name="bracket", rotate_x=90, place_on_bed=true)
```

The outline is an L in X-Y, pulled up 20 mm. Each hole runs through one leg. Printing it on its side puts the layer lines along the bend, where they're strongest.

---

## A Project Box

```
create_enclosure(name="pi", width=88, depth=60, height=28, wall=2, corner_radius=3)
add_hole(name="pi_box", diameter=10, y=0, z=10, axis="x", depth=3, from_top=false)
check_printability(names=["pi_box", "pi_lid"])
export_design(names=["pi_box", "pi_lid"], filename="pi-case")
```

The inside is 88 x 60 x 28 mm. The hole goes 3 mm in from the low-X side, through the 2 mm left wall only, 10 mm up, for a cable. The lid prints lip-up next to the box.

---

## An Action Figure Joint

```
create_shape(name="thigh", shape="cylinder", diameter=14, height=40)
create_shape(name="hip", shape="box", width=30, depth=20, height=15, x=60)
create_joint(name="hipj", joint="ball_socket", diameter=10)
describe_part(name="hipj_ball")
transform_part(name="hipj_ball", center=true, move_z=40)
combine_parts(name="thigh", base="thigh", others=["hipj_ball"])
```

`create_joint` makes `hipj_ball` and `hipj_socket` side by side. Center the ball over the thigh and lift its flat neck to the thigh's top (`z` = 40, its `max_mm[2]`), then union it. Then move the socket onto the hip's underside, rotate it so it opens downward, and union it there. The result's `joint` field gives the snap interference and tilt; print one pair as a test, and change `clearance` (0.1 stiffer, 0.3 looser) until the feel is right.

On the P1S, the 256 mm cube allows a figure up to about 250 mm tall printed in one piece, but separate limbs print stronger and need fewer supports.

---

## A Vase or Cup

```
revolve_outline(name="vase", points=[[0,0],[35,0],[25,60],[30,120],[0,120]])
hollow_part(name="vase", wall=2, open_top=true)
```

Or start from a primitive:

```
create_shape(name="cup", shape="cylinder", diameter=75, height=95)
hollow_part(name="cup", wall=2.4, open_top=true)
```

Twisted vases come from `extrude_outline` with `twist=120, top_scale=0.7`, then `hollow_part`.

---

## Fixing Up a Downloaded Model

```
import_mesh(name="part", path="~/Downloads/thing.stl")
check_printability(names=["part"])
transform_part(name="part", rotate_x=180, place_on_bed=true)
add_hole(name="part", diameter=3.4, x=0, y=0)
export_design(names=["part"], format="3mf")
```

`import_mesh` needs a watertight mesh; repair broken ones first in Bambu Studio (right-click > Repair).

---

## Sample Requests for an AI Assistant

- "Make a 60 mm hexagonal coaster, 4 mm thick, with a 1 mm raised rim, and export it for my P1S."
- "Design a box for a Raspberry Pi 5 with a lid and a hole for the USB-C cable."
- "Make me a name plate that says 'LUCA' with two screw holes."
- "Make a test pair of ball joints at 0.1, 0.2, and 0.3 mm clearance so I can find the right fit."
- "Check whether this STL fits my printer and needs supports."
- "Make a spiral vase 150 mm tall."
