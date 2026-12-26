<!-- Written by docs/generate.py from the program itself. Do not edit by hand. -->

# Shapes

The 31 shape templates with their dimensions and the names of their domains and boundaries, then the pieces a shape list is made of. `concursus describe <template>` prints the same.

## 1D templates

### line

Line (1D).

- Domains: domain
- Boundaries: left, right

| Dimension | Default | Meaning |
|---|---|---|
| `L` | `1` | length |
| `area` | `1` | cross-section area |

### layered_wall

Layered wall (1D).

- Domains: layer1, layer2, layer3 (up to layer8)
- Boundaries: left, interface1, interface2, right

| Dimension | Default | Meaning |
|---|---|---|
| `L1` | `0.1` | thickness of layer 1 |
| `L2` | `0.05` | thickness of layer 2 |
| `L3` | `0.02` | thickness of layer 3 |
| `L4` | `0` | thickness of layer 4, 0 for none |
| `L5` | `0` | thickness of layer 5, 0 for none |
| `L6` | `0` | thickness of layer 6, 0 for none |
| `L7` | `0` | thickness of layer 7, 0 for none |
| `L8` | `0` | thickness of layer 8, 0 for none |
| `area` | `1` | cross-section area |

## 2D templates

![The 2D templates at their default dimensions](../images/templates-2d.png)

### rectangle

Rectangle.

- Domains: domain
- Boundaries: left, right, bottom, top

| Dimension | Default | Meaning |
|---|---|---|
| `W` | `1` | width |
| `H` | `1` | height |

### channel

Straight channel.

- Domains: fluid
- Boundaries: inlet, outlet, wall_bottom, wall_top

| Dimension | Default | Meaning |
|---|---|---|
| `L` | `0.1` | length |
| `H` | `0.01` | height |

### channel_cylinder

Channel with a cylinder.

- Domains: fluid
- Boundaries: inlet, outlet, wall, cylinder

| Dimension | Default | Meaning |
|---|---|---|
| `L` | `2.2` | length |
| `H` | `0.41` | height |
| `D` | `0.1` | cylinder diameter |
| `xc` | `0.2` | cylinder centre x |
| `yc` | `0.2` | cylinder centre y |

### pillar_array

Channel with a pillar array.

- Domains: fluid
- Boundaries: inlet, outlet, wall, pillars

| Dimension | Default | Meaning |
|---|---|---|
| `L` | `4[mm]` | length |
| `H` | `1[mm]` | height |
| `D` | `0.15[mm]` | pillar diameter |
| `nx` | `6` | columns of pillars |
| `ny` | `3` | rows of pillars |
| `stagger` | `1` | 1 shifts every other column by half a pitch |

### backward_step

Backward-facing step.

- Domains: fluid
- Boundaries: inlet, outlet, wall

| Dimension | Default | Meaning |
|---|---|---|
| `H` | `1` | channel height after the step |
| `S` | `0.5` | step height |
| `L1` | `2` | length before the step |
| `L2` | `15` | length after the step |

### t_mixer

T mixer.

- Domains: fluid
- Boundaries: inlet1 (lower arm), inlet2 (upper arm), outlet, wall

| Dimension | Default | Meaning |
|---|---|---|
| `W` | `0.2[mm]` | main channel width |
| `Wi` | `0.2[mm]` | inlet arm width |
| `Li` | `0.6[mm]` | inlet arm length |
| `L` | `4[mm]` | main channel length |

### serpentine

Serpentine channel.

- Domains: fluid
- Boundaries: inlet, outlet, wall

| Dimension | Default | Meaning |
|---|---|---|
| `W` | `0.2[mm]` | channel width |
| `P` | `0.5[mm]` | pitch between legs |
| `H` | `2[mm]` | leg length |
| `n` | `5` | number of legs |

### finned_heat_sink

Finned heat sink on a chip.

- Domains: sink, chip
- Boundaries: surface (cooled), chip_bottom, chip_side, interface

| Dimension | Default | Meaning |
|---|---|---|
| `W` | `40[mm]` | base width |
| `Hb` | `5[mm]` | base thickness |
| `n` | `8` | number of fins |
| `tf` | `1.5[mm]` | fin thickness |
| `Hf` | `20[mm]` | fin height |
| `Wc` | `15[mm]` | chip width |
| `Hc` | `1[mm]` | chip thickness |

### plate_hole

Plate with a hole (quarter model).

- Domains: domain
- Boundaries: sym_x (left edge, x=0), sym_y (bottom edge, y=0), right, top, hole

| Dimension | Default | Meaning |
|---|---|---|
| `W` | `0.1` | half width |
| `H` | `0.1` | half height |
| `R` | `0.01` | hole radius |

### bilayer_beam

Two-layer beam.

- Domains: bottom_layer, top_layer
- Boundaries: left, right, bottom, top, interface

| Dimension | Default | Meaning |
|---|---|---|
| `L` | `0.1` | length |
| `h1` | `1[mm]` | bottom layer thickness |
| `h2` | `1[mm]` | top layer thickness |

### l_bracket

L bracket with a rounded corner.

- Domains: domain
- Boundaries: clamped (top end), loaded (right end), corner, surface

| Dimension | Default | Meaning |
|---|---|---|
| `A` | `0.1` | arm length |
| `tk` | `0.02` | arm thickness |
| `Rf` | `8[mm]` | inner corner radius |

### annulus

Annulus (cross-section).

- Domains: domain
- Boundaries: inner, outer

| Dimension | Default | Meaning |
|---|---|---|
| `Ri` | `0.01` | inner radius |
| `Ro` | `0.03` | outer radius |

### wire_in_box

Round conductor in a surrounding medium.

- Domains: conductor, medium
- Boundaries: surface (of the conductor), outer

| Dimension | Default | Meaning |
|---|---|---|
| `R` | `1[mm]` | conductor radius |
| `Rb` | `20[mm]` | outer radius of the medium |

### electrode_cell

Cell with two plate electrodes.

- Domains: electrolyte
- Boundaries: anode, cathode, wall, surface (top)

| Dimension | Default | Meaning |
|---|---|---|
| `W` | `20[mm]` | cell width |
| `H` | `10[mm]` | cell height |
| `te` | `1[mm]` | electrode thickness |
| `He` | `7[mm]` | electrode immersion depth |
| `gap` | `8[mm]` | gap between the electrodes |

## Axisymmetric templates

![The Axisymmetric templates at their default dimensions](../images/templates-axisymmetric.png)

### cylinder_axi

Cylinder or pipe interior.

- Domains: domain
- Boundaries: axis, inlet (z=0), outlet (z=L), wall

| Dimension | Default | Meaning |
|---|---|---|
| `R` | `5[mm]` | radius |
| `L` | `0.1` | length |

### pipe_with_wall

Pipe with a solid wall.

- Domains: fluid, wall
- Boundaries: axis, inlet, outlet, interface, outside, wall_ends

| Dimension | Default | Meaning |
|---|---|---|
| `R` | `5[mm]` | inner radius |
| `tw` | `1[mm]` | wall thickness |
| `L` | `0.1` | length |

### packed_column

Packed column with end spaces.

- Domains: inlet_space, bed, outlet_space
- Boundaries: axis, inlet, outlet, wall, bed_in, bed_out, open (inside the end spaces)

| Dimension | Default | Meaning |
|---|---|---|
| `R` | `10[mm]` | column radius |
| `L` | `40[mm]` | bed length |
| `Rin` | `2[mm]` | inlet and outlet port radius |
| `Hin` | `3[mm]` | open space before the bed |
| `Hout` | `3[mm]` | open space after the bed |

### venturi

Venturi or nozzle.

- Domains: fluid
- Boundaries: axis, inlet, outlet, wall

| Dimension | Default | Meaning |
|---|---|---|
| `R1` | `10[mm]` | pipe radius |
| `R2` | `5[mm]` | throat radius |
| `L1` | `30[mm]` | upstream length |
| `Lc` | `15[mm]` | converging length |
| `Lt` | `10[mm]` | throat length |
| `Ld` | `40[mm]` | diverging length |
| `L2` | `50[mm]` | downstream length |

### sphere_axi

Sphere or pellet.

- Domains: domain
- Boundaries: axis, surface

| Dimension | Default | Meaning |
|---|---|---|
| `R` | `1[mm]` | radius |

### coated_sphere

Sphere with a coating.

- Domains: core, coating
- Boundaries: axis, surface, interface

| Dimension | Default | Meaning |
|---|---|---|
| `R` | `0.5[mm]` | core radius |
| `tc` | `50[um]` | coating thickness |

### hollow_cylinder

Thick-walled cylinder.

- Domains: domain
- Boundaries: inner, outer, bottom, top

| Dimension | Default | Meaning |
|---|---|---|
| `Ri` | `0.05` | inner radius |
| `Ro` | `0.1` | outer radius |
| `H` | `0.05` | height |

### solenoid

Coil around a core in air.

- Domains: core, coil, air
- Boundaries: axis, outer, core_surface, coil_surface

| Dimension | Default | Meaning |
|---|---|---|
| `Rc` | `5[mm]` | core radius |
| `Lc` | `40[mm]` | core length |
| `gap` | `1[mm]` | core to coil gap |
| `tw` | `4[mm]` | coil thickness |
| `Lw` | `30[mm]` | coil length |
| `Rb` | `120[mm]` | radius of the air |

## 3D templates

![The 3D templates at their default dimensions](../images/templates-3d.png)

### box

Box.

- Domains: domain
- Boundaries: left, right, front, back, bottom, top

| Dimension | Default | Meaning |
|---|---|---|
| `Lx` | `1` | length in x |
| `Ly` | `1` | length in y |
| `Lz` | `1` | length in z |

### cylinder

Cylinder.

- Domains: domain
- Boundaries: inlet (x=0), outlet (x=L), wall

| Dimension | Default | Meaning |
|---|---|---|
| `R` | `0.01` | radius |
| `L` | `0.05` | length (along x) |

### sphere

Sphere.

- Domains: domain
- Boundaries: surface

| Dimension | Default | Meaning |
|---|---|---|
| `R` | `0.01` | radius |

### plate_holes_3d

Plate with a row of holes.

- Domains: domain
- Boundaries: left, right, front, back, bottom, top, holes

| Dimension | Default | Meaning |
|---|---|---|
| `L` | `0.12` | length |
| `W` | `0.04` | width |
| `tk` | `0.01` | thickness |
| `n` | `3` | number of holes |
| `D` | `0.012` | hole diameter |

### pin_heat_sink

Pin-fin heat sink.

- Domains: sink
- Boundaries: bottom, surface

| Dimension | Default | Meaning |
|---|---|---|
| `W` | `30[mm]` | base side |
| `Hb` | `4[mm]` | base thickness |
| `n` | `4` | pins per side |
| `D` | `4[mm]` | pin diameter |
| `Hp` | `15[mm]` | pin height |

### pipe_tee

Pipe tee.

- Domains: fluid
- Boundaries: inlet (x=0), outlet (x=L), branch, wall

| Dimension | Default | Meaning |
|---|---|---|
| `R` | `5[mm]` | main pipe radius |
| `Rb` | `3[mm]` | branch radius |
| `L` | `60[mm]` | main length |
| `Lb` | `20[mm]` | branch length from the axis |

### pipe_bend

90 degree pipe bend.

- Domains: fluid
- Boundaries: inlet, outlet, wall

| Dimension | Default | Meaning |
|---|---|---|
| `R` | `5[mm]` | pipe radius |
| `Rb` | `20[mm]` | bend radius |
| `L1` | `20[mm]` | straight inlet length |
| `L2` | `30[mm]` | straight outlet length |

## Pieces of a shape list

### In 2D

| Kind | Sizes and their defaults |
|---|---|
| `rectangle` | `x` `0`, `y` `0`, `w` `1`, `h` `1` |
| `circle` | `x` `0`, `y` `0`, `r` `0.5` |
| `ellipse` | `x` `0`, `y` `0`, `rx` `0.5`, `ry` `0.25` |
| `polygon` | `points` `[['0', '0'], ['1', '0'], ['0', '1']]` |

### In 3D

| Kind | Sizes and their defaults |
|---|---|
| `box` | `x` `0`, `y` `0`, `z` `0`, `lx` `1`, `ly` `1`, `lz` `1` |
| `cylinder` | `x` `0`, `y` `0`, `z` `0`, `r` `0.5`, `l` `1`, `axis` `z` |
| `sphere` | `x` `0`, `y` `0`, `z` `0`, `r` `0.5` |

### Settings every piece has

| Setting | Meaning | Default | Unit | Notes |
|---|---|---|---|---|
| `op` | Operation | `add` |  | add to the shape, cut out of it, or embed as a new region inside it. One of `add`, `cut`, `embed` |
| `domain` | Domain name | `domain` |  | the name physics and materials refer to |
| `boundary` | Boundary name |  |  | a name for the edges or faces of this shape |
| `repeat` | Repeat pattern |  |  | counts nx, ny, nz and steps dx, dy, dz in metres |
