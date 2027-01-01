// Compiled only in SnowTest. Runs in the test Form, against its own HWND.
// Exercises real WinForms layout and per-monitor coordinates without desktop input.
using System;
using System.Windows.Forms;
using System.Drawing;
using System.Runtime.InteropServices;

internal static class FrameCheck {
    [DllImport("user32.dll", EntryPoint="GetWindowLongW")]
    static extern int GetWindowLong(IntPtr hwnd,int index);
    [DllImport("user32.dll")] static extern uint GetDpiForWindow(IntPtr hwnd);
    [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr hwnd, int msg, IntPtr wParam, IntPtr lParam);
    static int Hit(Form form, Point point) {
        return (int)SendMessage(form.Handle,0x84,IntPtr.Zero,(IntPtr)((point.Y<<16)|(point.X&0xffff)));
    }
    static int[] Box(Rectangle b) {return new int[]{b.X,b.Y,b.Width,b.Height};}
    public static object Run(Form form, Control page, string action) {
        var screen = Screen.FromControl(form);
        var work = screen.WorkingArea;
        int half = work.Width/2;
        switch(action) {
            case "left":
            case "right":
                form.WindowState = FormWindowState.Normal;
                form.Bounds = new Rectangle(action=="left"?work.Left:work.Left+half,work.Top,half,work.Height);
                break;
            case "minimum":
                form.Bounds=new Rectangle(work.X,work.Y,100,100);
                break;
            case "check": break;
            default: throw new InvalidOperationException();
        }
        int style=GetWindowLong(form.Handle,-16);
        Rectangle client=form.RectangleToScreen(form.ClientRectangle);
        int edge=Hit(form,new Point(client.Left+client.Width/2,client.Top+1));
        Rectangle browser=page.RectangleToScreen(page.ClientRectangle);
        int max=-1,count=0;
        for(int x=browser.Right-1;x>browser.Right-200;--x){
            int ht=Hit(form,new Point(x,browser.Top+20));
            if(ht==9){max=x;count++;}
        }
        return new {
            nativeFrame=(style&0x00cf0000)==0x00cf0000, popup=(style&unchecked((int)0x80000000))!=0,
            display=Box(screen.Bounds),work=Box(work),window=Box(form.Bounds),
            content=Box(client),browser=Box(browser),state=form.WindowState.ToString(),
            dpi=GetDpiForWindow(form.Handle),edge=edge,maxButton=count
        };
    }
}
