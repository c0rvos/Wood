"""A native local folder picker that does not require Explorer or its network shell."""
from pathlib import Path


def pick(owner):
    from System.Drawing import Color, Font, Size
    from System.Windows.Forms import (Button, DialogResult, Form, FormBorderStyle,
                                      FormStartPosition, Keys, Label, ListBox, TextBox)
    from .source import check_name, inspect
    from backend.providers.models import ModelError

    dialog = Form()
    dialog.Text = "WOOD · Choose a project folder"
    dialog.ClientSize = Size(590, 420)
    dialog.StartPosition = FormStartPosition.CenterParent
    dialog.FormBorderStyle = FormBorderStyle.FixedDialog
    dialog.MinimizeBox = dialog.MaximizeBox = False
    dialog.ShowInTaskbar = False
    dialog.BackColor = Color.FromArgb(40,32,61)
    dialog.ForeColor = Color.WhiteSmoke
    dialog.Font = Font("Segoe UI", 10)

    def add(control, text, x, y, width, height):
        control.Text = text
        control.SetBounds(x,y,width,height)
        if not isinstance(control,Label):
            control.BackColor = Color.FromArgb(57,46,79)
            control.ForeColor = Color.WhiteSmoke
        dialog.Controls.Add(control)
        return control

    path = add(TextBox(),"",18,18,438,30)
    go = add(Button(),"Go",464,15,52,32)
    up = add(Button(),"Up",520,15,52,32)
    folders = add(ListBox(),"",18,62,554,256)
    note = add(Label(),"",18,320,554,44)
    cancel = add(Button(),"Cancel",310,370,104,34)
    choose = add(Button(),"Select folder",424,370,148,34)
    choose.BackColor = Color.FromArgb(255,205,159)
    choose.ForeColor = dialog.BackColor
    dialog.CancelButton = cancel
    cancel.DialogResult = DialogResult.Cancel
    current = Path.home()
    result = None

    def visit(folder):
        nonlocal current
        try:
            if not folder.is_absolute() or str(folder).startswith(("\\\\","//")):
                raise ValueError
            inspect(folder, True)
            names = []
            for child in folder.iterdir():
                try:
                    check_name(child.name)
                    inspect(child, True)
                    names.append(child.name)
                except (OSError, ModelError):
                    continue
            current = folder
            path.Text = str(folder)
            folders.Items.Clear()
            for name in sorted(names,key=str.casefold):
                folders.Items.Add(name)
            note.Text = "Double-click a folder to enter it, or paste a local path. Choose a trusted folder."
        except (OSError, ModelError, ValueError):
            note.Text = "Cannot open that folder. Enter a local path you can access."

    def entered():
        return Path(path.Text.strip().strip('"'))

    def target():
        if entered()==current and folders.SelectedIndex>=0:
            return current/str(folders.SelectedItem)
        return entered()

    def key(_, event):
        if event.KeyCode==Keys.Enter:
            event.SuppressKeyPress = True
            visit(target())

    def accept(*_):
        nonlocal result
        result = str(target())
        dialog.DialogResult = DialogResult.OK

    path.KeyDown += key
    folders.KeyDown += key
    folders.DoubleClick += lambda *_:visit(target())
    up.Click += lambda *_:visit(current.parent)
    go.Click += lambda *_:visit(entered())
    choose.Click += accept
    try:
        visit(current)
        return result if dialog.ShowDialog(owner)==DialogResult.OK else None
    finally:
        dialog.Dispose()
