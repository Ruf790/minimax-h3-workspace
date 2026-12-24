"""Isolated browser + native WinForms dialog tests. No actual project or app closure."""
import ast
from pathlib import Path

app = Path(__file__).parents[1]
src = ast.parse((app/'main.py').read_text(encoding='utf-8'))
names = {'dialog_palette','create_close_dialog'}
body = [x for x in src.body if isinstance(x,ast.FunctionDef) and x.name in names or isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='DEFAULT_DIALOG_PALETTE' for t in x.targets)]
ns = {}
exec(compile(ast.Module(body=body,type_ignores=[]),'<dialog-test>','exec'),ns)
import clr
clr.AddReference('System.Windows.Forms')
clr.AddReference('System.Drawing')
from System.Threading import ApartmentState, Thread, ThreadStart
from System.Windows.Forms import DialogResult, Timer, Button
errors = []
def native_test():
    try:
        for active,choice in [(False,'Остаться'),(True,'Закрыть программу'),(False,'×')]:
            d=ns['create_close_dialog'](None,active,{'surface':'#1a2333','text':'#e6ecf5','accent':'#2fb5a8','surface2':'#222d41','muted':'#93a2bb','line':'#3a4a69','warn':'#ffb547'})
            assert d.BackColor.R==26 and d.BackColor.G==35 and d.BackColor.B==51
            assert d.AcceptButton.DialogResult==DialogResult.Cancel and d.CancelButton.DialogResult==DialogResult.Cancel
            assert any(c.Text=='Закрыть программу?' for c in d.Controls)
            assert any('В очереди' in c.Text for c in d.Controls)==active
            btn=next(c for c in d.Controls if isinstance(c,Button) and c.Text==choice)
            # A hidden form can be constructed and its controls inspected without
            # pumping an interactive Windows message loop on the user's desktop.
            assert btn.DialogResult==(DialogResult.OK if choice=='Закрыть программу' else DialogResult.Cancel)
            assert d.Region is not None and btn.Region is not None
            from System.Drawing import Bitmap, Rectangle
            bitmap=Bitmap(d.Width,d.Height)
            try: d.DrawToBitmap(bitmap,Rectangle(0,0,d.Width,d.Height))
            finally: bitmap.Dispose();d.Dispose()
    except BaseException:
        import traceback
        errors.append(traceback.format_exc())
t=Thread(ThreadStart(native_test));t.SetApartmentState(ApartmentState.STA);t.Start();t.Join()
assert not errors,errors
assert ns['dialog_palette']({'accent':'invalid'})['accent']=='#e8264f'
print('PASS: native themed card rendered, safe default, close/stay/cross results, active queue, palette validation')

