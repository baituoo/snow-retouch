using System;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Windows.Forms;

// Keep an ordinary overlapped, sizable HWND. Windows owns moving, snapping,
// restore rectangles, taskbars and monitor changes. Only the caption is custom.
internal class SnapFrame : Form {
    const int WM_GETMINMAXINFO = 0x0024, WM_NCCALCSIZE = 0x0083, WM_NCHITTEST = 0x0084;
    const int WM_DPICHANGED = 0x02e0, WM_NCACTIVATE = 0x0086;
    const int HTCLIENT = 1, HTMAXBUTTON = 9, HTTOP = 12, HTTOPLEFT = 13, HTTOPRIGHT = 14;
    [StructLayout(LayoutKind.Sequential)]
    struct Rect { public int Left, Top, Right, Bottom; }
    [StructLayout(LayoutKind.Sequential)]
    struct TrackInfo { public Point Reserved, MaxSize, MaxPosition, MinTrackSize, MaxTrackSize; }
    [DllImport("user32.dll")] static extern bool IsZoomed(IntPtr hwnd);
    [DllImport("user32.dll")] static extern uint GetDpiForWindow(IntPtr hwnd);
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr hwnd, int attribute, ref int value, int size);

    [DllImport("user32.dll")] static extern bool IsWindowArranged(IntPtr hwnd);
    [DllImport("user32.dll",EntryPoint="SystemParametersInfoW")]
    static extern bool SystemSetting(uint action, uint unused, out int value, uint flags);

    int dpi = 96;
    Rectangle maximizeButton;
    int buttonLayoutWidth;
    protected SnapFrame() {
        FormBorderStyle = FormBorderStyle.Sizable;
        ControlBox = MinimizeBox = MaximizeBox = true;
        AutoScaleMode = AutoScaleMode.None;
    }

    protected void SetMaximizeButton(Rectangle bounds, int clientWidth) {
        maximizeButton = bounds;
        buttonLayoutWidth = clientWidth;
    }

    int Pixels(int dips) { return (dips * Math.Max(96, dpi) + 48) / 96; }
    void UpdateTopBorder() {
        if (WindowState == FormWindowState.Minimized) return;
        var next = new Padding(0, WindowState == FormWindowState.Maximized ? 0 : Pixels(4), 0, 0);
        if (Padding != next) Padding = next;
    }
    protected override void OnHandleCreated(EventArgs e) {
        base.OnHandleCreated(e);
        try { dpi = (int)GetDpiForWindow(Handle); } catch (EntryPointNotFoundException) {}
        int dark = 1;
        DwmSetWindowAttribute(Handle, 20, ref dark, sizeof(int));
        UpdateTopBorder();
    }
    bool draggingFromMax;
    int moveCount;
    Point movePoint;
    int moveId;
    static bool EnabledSetting(uint action) {
        int value;
        return SystemSetting(action,0,out value,0) && value != 0;
    }
    // With an extremely fast caption drag Windows may consume its only
    // WM_MOVING message restoring the maximized form. Leave ordinary drags
    // and all layouts already chosen by Windows entirely to the shell.
    void FinishSingleMove() {
        var at = Control.MousePosition;
        if (at != movePoint || WindowState != FormWindowState.Normal) return;
        var screen = Screen.FromPoint(at);
        if (!EnabledSetting(0x0082) || !EnabledSetting(0x0090)) return; // WINARRANGING + DOCKMOVING
        int threshold;
        if (!SystemSetting(0x007e,0,out threshold,0)) threshold = 1;
        threshold = Math.Max(1, Math.Min(16, threshold));
        Rectangle work = screen.WorkingArea, full = screen.Bounds;
        bool left = at.X <= full.Left + threshold, right = at.X >= full.Right - 1 - threshold;
        if ((!left && !right) || at.Y < work.Top + work.Height/6 ||
            at.Y >= work.Bottom - work.Height/6 || work.Width/2 < Pixels(462)) return;
        // Do not take a window away from the adjacent monitor at a seam.
        Point past = new Point(left ? full.Left-1 : full.Right,at.Y);
        foreach (var other in Screen.AllScreens) if (other.Bounds.Contains(past)) return;
        var restored = Bounds;
        int id = moveId;
        var timer = new Timer { Interval = 135 };
        timer.Tick += delegate {
            timer.Dispose();
            if (IsDisposed || !IsHandleCreated || moveId != id || Bounds != restored ||
                WindowState != FormWindowState.Normal || Control.MouseButtons != MouseButtons.None) return;
            try { if (IsWindowArranged(Handle)) return; } catch (EntryPointNotFoundException) {}
            var client = RectangleToScreen(ClientRectangle);
            int border = Math.Max(0, client.Left - Left - 1);
            int middle = work.Left + work.Width/2;
            Bounds = Rectangle.FromLTRB((left ? work.Left : middle)-border,work.Top,
                                        (left ? middle : work.Right)+border,work.Bottom+border);
        };
        timer.Start();
    }
    int nativeResizeDepth;
    protected override void SetBoundsCore(int x, int y, int width, int height, BoundsSpecified specified) {
        // During WM_WINDOWPOSCHANGED WinForms recalculates restored bounds
        // using the stock title bar. Keep the client area selected by Windows
        // when the nested call would add exactly that hidden non-client inset.
        if (nativeResizeDepth > 0 && IsHandleCreated && WindowState == FormWindowState.Normal &&
            specified == BoundsSpecified.All && x == Left && y == Top && width == Width && height > Height) {
            var expected = base.SizeFromClientSize(ClientSize);
            if (Math.Abs(expected.Height - height) <= 1) height = Height;
        }
        base.SetBoundsCore(x,y,width,height,specified);
    }
    protected override void OnResize(EventArgs e) {
        base.OnResize(e);
        UpdateTopBorder();
    }
#if SNAP_TEST
    // Observe this test form's own move loop, including Windows' restore step.
    readonly System.Text.StringBuilder moveTrace = new System.Text.StringBuilder();
    void TraceMove(Message m) {
        if (m.Msg != 0x112 && m.Msg != 0x231 && m.Msg != 0x232 && m.Msg != 0x216 &&
            m.Msg != 0xA1 && m.Msg != 0x5 && m.Msg != 0x3 && m.Msg != 0x1f) return;
        moveTrace.AppendFormat("{0:HH:mm:ss.fff} {1:X4} {2:X} {3} {4} {5}\n",
            DateTime.Now,m.Msg,m.WParam.ToInt64(),WindowState,Bounds,Control.MousePosition);
        if(m.Msg==0x232 || moveTrace.Length>16000) {
            System.IO.File.AppendAllText(System.IO.Path.Combine(Program.Root,"build","snap-move.txt"),moveTrace.ToString());
            moveTrace.Clear();
        }
    }
#endif
    protected override void WndProc(ref Message m) {
#if SNAP_TEST
        if (moveTrace!=null) TraceMove(m);
#endif
        switch (m.Msg) {
            case 0x0231: // WM_ENTERSIZEMOVE
                ++moveId;
                draggingFromMax = WindowState == FormWindowState.Maximized;
                moveCount = 0;
                break;
            case 0x0216: // WM_MOVING
                if (draggingFromMax) { ++moveCount; movePoint = Control.MousePosition; }
                break;
            case 0x001f: // WM_CANCELMODE
                draggingFromMax = false;
                break;
            case 0x0232: // WM_EXITSIZEMOVE
                base.WndProc(ref m);
                if (draggingFromMax && moveCount == 1 && !IsDisposed) FinishSingleMove();
                draggingFromMax = false;
                return;
            case 0x0047: // WM_WINDOWPOSCHANGED
            case 0x0005: // WM_SIZE
                nativeResizeDepth++;
                try { base.WndProc(ref m); } finally { nativeResizeDepth--; }
                return;
            case WM_NCCALCSIZE:
                // For both RECT and NCCALCSIZE_PARAMS, the proposed rect is first.
                // Preserve system resize insets on the sides and bottom. When
                // zoomed the invisible top border lies outside the work area.
                if (m.LParam == IntPtr.Zero) break;
                Rect proposed = (Rect)Marshal.PtrToStructure(m.LParam, typeof(Rect));
                base.WndProc(ref m);
                Rect content = (Rect)Marshal.PtrToStructure(m.LParam, typeof(Rect));
                int border = Math.Max(0, content.Left - proposed.Left);
                content.Top = proposed.Top + (IsZoomed(m.HWnd) ? border : 0);
                Marshal.StructureToPtr(content, m.LParam, false);
                m.Result = IntPtr.Zero;
                return;
            case WM_GETMINMAXINFO:
                base.WndProc(ref m);
                if (m.LParam == IntPtr.Zero) return;
                var limits = (TrackInfo)Marshal.PtrToStructure(m.LParam, typeof(TrackInfo));
                // A 900px hard minimum used to prevent halves on smaller displays.
                limits.MinTrackSize = new Point(Pixels(462), Pixels(360));
                Marshal.StructureToPtr(limits, m.LParam, false);
                return;
            case WM_DPICHANGED:
                dpi = (int)(m.WParam.ToInt64() & 65535);
                var target = (Rect)Marshal.PtrToStructure(m.LParam, typeof(Rect));
                base.WndProc(ref m);
                if (WindowState == FormWindowState.Normal)
                    Bounds = Rectangle.FromLTRB(target.Left, target.Top, target.Right, target.Bottom);
                UpdateTopBorder();
                return;
            case WM_NCACTIVATE:
                // Don't paint the standard caption over the WebView on focus changes.
                m.LParam = new IntPtr(-1);
                break;
            case WM_NCHITTEST:
                Point p = PointToClient(new Point(unchecked((int)m.LParam.ToInt64())));
                if (!ClientRectangle.Contains(p)) break;
                if (WindowState == FormWindowState.Normal && p.Y < Padding.Top) {
                    m.Result = (IntPtr)(p.X < Pixels(10) ? HTTOPLEFT :
                        p.X >= ClientSize.Width - Pixels(10) ? HTTOPRIGHT : HTTOP);
                } else if (Math.Abs(buttonLayoutWidth - ClientSize.Width) <= 1 && maximizeButton.Contains(p)) {
                    m.Result = (IntPtr)HTMAXBUTTON;
                } else {
                    // WebView2 uses its app-region map to pass caption drags,
                    // double clicks and the window menu to this native window.
                    m.Result = (IntPtr)HTCLIENT;
                }
                return;
        }
        base.WndProc(ref m);
    }
}
