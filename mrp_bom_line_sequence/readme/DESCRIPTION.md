Odoo already lets you reorder the components of a bill of materials by
dragging them. This module also shows the position of each component as
a number in the components list, which can be edited to move the line.

Adding a line numbers all the lines 1, 2, 3, ... in their order, also
when it is created outside the form view (by code or import), where the
new line goes at the end of the bill of materials. Typing a number on a
line or deleting a line does not renumber the others, so two lines can
share a number, or the numbering can have a gap, until a line is added.
Duplicating a bill of materials keeps the numbering of its lines.
