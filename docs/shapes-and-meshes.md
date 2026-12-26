# Shapes and meshes

There are three ways to describe a shape: a template, a list of simple pieces, or a STEP file from a CAD program.

## Templates

```yaml
geometry:
  template: finned_heat_sink
  params: {W: "40[mm]", n: 8, Hf: "20[mm]"}
```

Dimensions you leave out keep their defaults. Every template names its domains and boundaries. The [reference](reference/shapes.md)
has all 31 with pictures. `concursus describe finned_heat_sink` prints one of them, and `concursus new finned_heat_sink -o m.yaml`
writes a file with its dimensions filled in.

A template is 1D, 2D in x and y, axisymmetric in r and z, or 3D. In an axisymmetric model `r` is the distance from the axis and
`z` runs along it. Pipes, columns, coils and spheres are much cheaper that way than in 3D.

There is no 1D model in r. Use a thin axisymmetric strip.

## A list of pieces

```yaml
name: Plate with a row of holes and a heated strip
geometry:
  dim: 2
  params: {W: "60[mm]", H: "20[mm]", Rh: "3[mm]", n: 4}
  shapes:
    - {kind: rectangle, w: W, h: H, domain: plate}
    - {kind: circle, x: "W/(2*n)", y: "H/2", r: Rh, op: cut, boundary: holes, repeat: {nx: n, dx: "W/n"}}
    - {kind: rectangle, w: W, h: "2[mm]", op: embed, domain: heater}
mesh: {h: "2[mm]", refine: {holes: "0.5[mm]"}}
materials: {plate: aluminum, heater: copper}
physics:
  - type: heat
    per_domain:
      heater: {Q: "4e6[W/m^3]"}
    boundaries:
      holes: {type: convection, h: 200, T_ext: "20[degC]"}
outputs:
  T_max_C: {kind: max, expr: "T - 273.15"}
```

```text
Outputs:
  T_max_C = 52.13994
```

![The shape, its mesh and its boundary names](images/shape-list.png)

The pieces are worked through from top to bottom.

- `op: add` joins the piece to the domain it names. This is the default. Pieces of different domains may touch but should not
  overlap. Use `embed` for a region inside another.
- `op: cut` takes it away from everything before it.
- `op: embed` replaces what was there with a new domain.
- `repeat` copies a piece in a row or a grid.
- `boundary` names the edges or faces the piece makes.

In 2D the pieces are rectangles, circles, ellipses and polygons. In 3D they are boxes, cylinders and spheres. A rectangle and
a box are placed by their lower left corner, the round ones by their centre, and a cylinder by the centre of its base.

Flat outer sides without a name are called `left`, `right`, `bottom` and `top`, in 3D also `front` and `back`. The line between two domains is `interface`.
To name something else, test where the centre of each edge or face lies:

```yaml
geometry:
  dim: 2
  shapes:
    - {kind: rectangle, w: "60[mm]", h: "20[mm]"}
    - {kind: circle, x: "60[mm]", y: "10[mm]", r: "4[mm]", op: cut}
  select: {notch: "x > 50e-3 and x < 59.9e-3 and y > 5e-3 and y < 15e-3"}
```

Lengths in the test are in metres.

## A STEP file

```yaml
geometry: {step: bracket.step, scale: 1e-3}
```

`scale` is the length of one unit of the file in metres, so 1e-3 is for a file in millimetres. Names given in the CAD program
are kept. Faces without a name become `face1`, `face2` and so on. Use `concursus check` or the window to see which is which.

## The mesh

Leave `mesh` out to begin with. The program then picks an element size from the shape and puts several elements across thin
parts. When a result matters, refine where things change fast:

```yaml
mesh:
  h: "2[mm]"                                      # largest element
  refine: {corner: "0.2[mm]", coating: "50[um]"}  # finer at a boundary or in a domain
```

Places that need small elements are corners under stress, the walls of a fast flow, the first layer of a sudden heating, and
the depth in which light is absorbed.

`concursus refine model.yaml` solves on three meshes and prints how the outputs change. If the last change is larger than you
can accept, refine further. In a time-dependent model it refines the mesh only, so lower `tol` in the study as well.

`order: 3` often helps more than smaller elements when the solution is smooth.
