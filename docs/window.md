# The window

```sh
concursus gui fin.yaml
```

The window edits the model file and starts the same commands you would type. Nothing is stored anywhere else. You can edit a
file in the window today and with a text editor tomorrow, and your comments stay in place.

![The Model workspace with the fin of the first chapter](images/window-model.png)

## The top bar

| Control | What it does |
|---|---|
| File | Open, Save, Save as, Undo, Redo, Add the app icon, Update Concursus |
| New from an example... | opens a copy of an example, with its comments |
| Model, Results | the two workspaces, Ctrl+1 and Ctrl+2 |
| Find a setting | jumps to any setting, parameter or part by a piece of its name, Ctrl+K |
| Check | lists everything that needs fixing, Ctrl+E |
| Refine mesh | solves on finer meshes and shows in the Log tab how far the outputs move. Nothing is kept as a run |
| Sweep | runs a sweep saved in the file, or makes a new one |
| Stop | ends the run and keeps what was computed so far, Ctrl+. |
| Run | saves the file, solves, and keeps the result, Ctrl+R |

On a Mac, press Cmd where this page says Ctrl.

## The Model workspace

**The tree** on the left shows the file section by section. A green dot is a part that is set and in order, a hollow one a
part left at its defaults. Red and orange dots have a problem or a warning. Right-click a part, or press Add, to put in a
parameter, a material, a physics module, a boundary condition, a study step, an output, a view or a sweep.

**The form** in the middle shows the settings of whatever is selected in the tree. Every field takes a number, a formula or
a parameter name. A change goes into the file at once and is one step of Undo. Save, Check and Run also take a number that
is still being typed. A run does not start while a field holds something it can't use, such as 2.5 for the element
order. Rest the mouse on a field whose text is cut off to read all of it.

**Units** stand beside the number. A new field starts in SI units. There are two ways to use another one:

- Click the unit and pick one from the list. The number stays as it is, so 25 m becomes 25 mm. To change the unit and keep the
  size, take the unit under "Convert, same size", which turns 0.025 m into 25 mm. The list shows the number you will get.
- Type it after the number: `25 mm`, `80 °C` or `5 W/cm^2`. This also works for units that are not in the list.
  After a list or a range one unit counts for all values, as in `20, 30, 40 mm`.

![A field with the list of its units open](images/window-units.png)

The unit is written into the model file with the number, as in `25[mm]`. A plain number in the file is in SI units. A unit that does
not fit, such as `25 kg` for a length, is marked in red under the field and the model does not run. See
[which units fit](expressions.md#a-unit-has-to-fit). A formula is worked out in SI units, so the unit beside it is grey. Write units inside the formula, as in `2*W + 3[mm]`.

**The shape** is on the right. The buttons beside it zoom in and out, bring the whole shape back into view (Fit), and turn or
tilt a 3D model in steps of 15 degrees. Hold a button down to go on. The mouse does the same: drag to turn, use the wheel to zoom,
and drag with the middle button to move the shape. "Look from" shows it from one of the standard sides. A flat model has only
Zoom and Fit, and dragging moves it. Tick Names to see what the boundaries are called and Mesh to see the elements. The
selected boundary is orange. Clicking a face takes you to the setting that uses it.
Clicking a domain takes you to a physics module that names it, or else to its material or to the physics that holds everywhere.

![A 3D model, with the heated face selected](images/window-3d.png)

**The Model file** tab beside it is the whole file as text. Typing there and typing in a form have the same effect. A list
of shapes can only be edited here, because there is no form for it yet.

**Along the bottom** are the problems found, the log, the progress of a run with its convergence, and the commands that were
run. The corner on the right shows the lines of the file that belong to the selected part, and below them the command that
makes the same change from a terminal.

## The Results workspace

![The Results workspace with two views of a flow](images/window-results.png)

Every run started in the window is kept in a folder beside the model file, `fin.runs` for `fin.yaml`. They are listed under
**Runs** with what was changed: the values given with the run, and the settings that differ from the run before it. Tick Compare on a second run to see the two side by side. Right-click a run to rename or
delete it. Deleting removes its folder for good.

**Views** are the pictures. Add a view offers a heat map, a slice or surface of a 3D model, a line graph along a cut, a value at
a point over time, the outputs over time, the shape, and a map of a sweep. A view you want to keep with the model gets a tick
at "Keep this view in the model file".

A slice or a surface of a 3D model is drawn as a flat picture first, and pointing at a slice reads its value. Tick "Rotate in
3D" above the pictures to see it in the 3D view, with the same buttons as beside the shape.

**Colour range** decides what the colours span. All times keeps one scale while you step through time, which is what you want
for comparing. This time fits the scale to the moment shown.

The bar below the pictures steps through the stored times of a time-dependent run or plays them. Above are the layouts with
one, two or four panes, and buttons that save pictures, an animation, or files for ParaView.

**Numbers** holds the named outputs, the balances, and a table of every kept run that can be saved as CSV.

## Not there yet

- There is no guided set-up for a new model. Start from an example.
- A part of a model cannot be switched off. Delete it and use Undo, or keep a copy of the file.
- The 3D view has no clipping plane, and pointing at it does not read a value. Use a slice, or a point view.
- The convergence graph stays empty in time-dependent runs.
