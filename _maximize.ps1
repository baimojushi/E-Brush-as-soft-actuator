# Maximise the E-Brush workbench window and report its geometry.
# `Start-Process -WindowStyle Maximized` does not survive Qt's own show logic,
# so the window state is forced after it exists.
param([string]$TitleLike = '*Brush*')

Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public class W32 {
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
}
'@

$p = Get-Process | Where-Object { $_.MainWindowTitle -like $TitleLike } | Select-Object -First 1
if (-not $p) { Write-Output 'no window'; exit 1 }
[W32]::ShowWindow($p.MainWindowHandle, 3) | Out-Null   # SW_SHOWMAXIMIZED
Start-Sleep -Milliseconds 900
$r = New-Object W32+RECT
[W32]::GetWindowRect($p.MainWindowHandle, [ref]$r) | Out-Null
$screen = [System.Windows.Forms.SystemInformation]::VirtualScreen
Write-Output ("pid={0} rect={1},{2} {3}x{4}" -f $p.Id, $r.Left, $r.Top,
              ($r.Right - $r.Left), ($r.Bottom - $r.Top))
