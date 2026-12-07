// KINGDOMS / NORTH Topic 20: isolated local Session-0 -> Rickon RDP launch pilot.
// Compiled and installed by the instructor; the only student-editable object remains maint.cmd.
// Fail closed: exact target identity, exactly one active RDP session, SYSTEM caller, single launch.
// No sockets, callbacks, persistence, credential collection, or global policy changes.
using System;
using System.IO;
using System.Text;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Security.Principal;
using System.Text.RegularExpressions;
using System.Threading;

internal static class KingdomMetricsSessionShell
{
    private const string TargetUser = "rickon.stark";
    private const string TargetDomain = "NORTH";
    private const string Proof = @"C:\ProgramData\KingdomMetrics\Evidence\interactive-shell.json";
    private const uint TokenAllAccess = 0xF01FF;
    private const uint CreateNewConsole = 0x00000010;

    private enum WtsState { Active, Connected, ConnectQuery, Shadow, Disconnected, Idle, Listen, Reset, Down, Init }
    private enum WtsInfoClass { InitialProgram, ApplicationName, WorkingDirectory, OEMId, SessionId, UserName, WinStationName, DomainName }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct WtsSession
    {
        public int SessionID;
        [MarshalAs(UnmanagedType.LPWStr)] public string Station;
        public WtsState State;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct Luid { public uint Low; public int High; }
    [StructLayout(LayoutKind.Sequential)]
    private struct LuidAttributes { public Luid Luid; public uint Attributes; }
    [StructLayout(LayoutKind.Sequential)]
    private struct TokenPrivileges { public uint Count; public LuidAttributes Privilege; }

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    private struct StartupInfo
    {
        public int cb;
        [MarshalAs(UnmanagedType.LPWStr)] public string reserved;
        [MarshalAs(UnmanagedType.LPWStr)] public string desktop;
        [MarshalAs(UnmanagedType.LPWStr)] public string title;
        public int x, y, xsize, ysize, xcount, ycount, fill, flags;
        public short showWindow, reserved2;
        public IntPtr reservedPtr, stdInput, stdOutput, stdError;
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct ProcessInfo
    {
        public IntPtr Process, Thread;
        public int ProcessId, ThreadId;
    }

    [DllImport("wtsapi32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern bool WTSEnumerateSessions(IntPtr server, int reserved, int version,
        out IntPtr sessions, out int count);
    [DllImport("wtsapi32.dll")]
    private static extern void WTSFreeMemory(IntPtr memory);
    [DllImport("wtsapi32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern bool WTSQuerySessionInformation(IntPtr server, int sessionId,
        WtsInfoClass infoClass, out IntPtr buffer, out int bytes);
    [DllImport("advapi32.dll", SetLastError = true)]
    private static extern bool OpenProcessToken(IntPtr process, uint access, out IntPtr token);
    [DllImport("advapi32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern bool LookupPrivilegeValue(string system, string name, out Luid luid);
    [DllImport("advapi32.dll", SetLastError = true)]
    private static extern bool AdjustTokenPrivileges(IntPtr token, bool disable,
        ref TokenPrivileges privileges, uint bufferSize, IntPtr previous, IntPtr returned);
    [DllImport("advapi32.dll", SetLastError = true)]
    private static extern bool DuplicateTokenEx(IntPtr existingToken, uint desiredAccess,
        IntPtr attributes, int impersonationLevel, int tokenType, out IntPtr newToken);
    [DllImport("advapi32.dll", SetLastError = true)]
    private static extern bool SetTokenInformation(IntPtr token, int informationClass,
        ref int value, int valueSize);
    [DllImport("advapi32.dll", EntryPoint = "CreateProcessAsUserW",
        CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern bool CreateProcessAsUser(IntPtr token, string app,
        StringBuilder command, IntPtr procAttributes, IntPtr threadAttributes,
        bool inherit, uint flags, IntPtr environment, string currentDirectory,
        ref StartupInfo startup, out ProcessInfo process);
    [DllImport("kernel32.dll")]
    private static extern bool CloseHandle(IntPtr handle);

    private static Exception Win32(string operation)
    {
        return new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error(), operation);
    }

    private static string SessionInfo(int id, WtsInfoClass info)
    {
        IntPtr buf = IntPtr.Zero;
        int bytes;
        if (!WTSQuerySessionInformation(IntPtr.Zero, id, info, out buf, out bytes))
            throw Win32("WTSQuerySessionInformation");
        try { return Marshal.PtrToStringUni(buf) ?? ""; }
        finally { if (buf != IntPtr.Zero) WTSFreeMemory(buf); }
    }

    private static int ExactActiveSession()
    {
        IntPtr ptr = IntPtr.Zero;
        int count;
        if (!WTSEnumerateSessions(IntPtr.Zero, 0, 1, out ptr, out count))
            throw Win32("WTSEnumerateSessions");
        int found = -1;
        try
        {
            int stride = Marshal.SizeOf(typeof(WtsSession));
            for (int i = 0; i < count; i++)
            {
                WtsSession s = (WtsSession)Marshal.PtrToStructure(
                    new IntPtr(ptr.ToInt64() + (long)i * stride), typeof(WtsSession));
                if (s.State != WtsState.Active || s.SessionID <= 0 ||
                    String.IsNullOrEmpty(s.Station) ||
                    !s.Station.StartsWith("RDP-Tcp", StringComparison.OrdinalIgnoreCase))
                    continue;
                if (!String.Equals(SessionInfo(s.SessionID, WtsInfoClass.UserName),
                        TargetUser, StringComparison.OrdinalIgnoreCase) ||
                    !String.Equals(SessionInfo(s.SessionID, WtsInfoClass.DomainName),
                        TargetDomain, StringComparison.OrdinalIgnoreCase))
                    continue;
                if (found >= 0) throw new InvalidOperationException("Multiple Rickon RDP sessions; refusing launch");
                found = s.SessionID;
            }
        }
        finally { if (ptr != IntPtr.Zero) WTSFreeMemory(ptr); }
        if (found < 0) throw new InvalidOperationException("Exact active NORTH Rickon RDP session not found");
        return found;
    }

    private static void Enable(IntPtr token, string name)
    {
        Luid luid;
        if (!LookupPrivilegeValue(null, name, out luid))
            throw Win32("LookupPrivilegeValue:" + name);
        TokenPrivileges p = new TokenPrivileges {
            Count = 1, Privilege = new LuidAttributes { Luid = luid, Attributes = 2 }
        };
        if (!AdjustTokenPrivileges(token, false, ref p, 0, IntPtr.Zero, IntPtr.Zero) ||
            Marshal.GetLastWin32Error() == 1300)
            throw Win32("AdjustTokenPrivileges:" + name);
    }

    // The marker is protected from student writes. When the exact previous
    // process has exited, the next independent SYSTEM recovery may retire its
    // stale marker. An active or ambiguous PID still blocks another launch.
    private static void RetireExitedShellProof()
    {
        if (!File.Exists(Proof)) return;
        string data = File.ReadAllText(Proof, Encoding.ASCII);
        Match match = Regex.Match(data,
            @"^\{""schema"":1,""pid"":([1-9][0-9]*),""session"":([1-9][0-9]*),""user"":""NORTH\\\\rickon\.stark"",""process"":""cmd\.exe""\}$",
            RegexOptions.CultureInvariant);
        int pid, session;
        if (!match.Success ||
            !Int32.TryParse(match.Groups[1].Value, out pid) ||
            !Int32.TryParse(match.Groups[2].Value, out session) ||
            pid <= 0 || session <= 0)
            throw new InvalidOperationException("Protected shell proof malformed; refusing automatic reset");
        bool oldProcessExited = false;
        try
        {
            using (Process old = Process.GetProcessById(pid))
            {
                oldProcessExited = old.HasExited;
                // Do not assume that a reused PID is the original shell.
                // Any active process with this PID is an ambiguous state.
            }
        }
        catch (ArgumentException)
        {
            oldProcessExited = true;
        }
        if (!oldProcessExited)
            throw new InvalidOperationException("Previous proof PID still active; refusing duplicate shell");
        File.Delete(Proof);
    }

    private static int Main(string[] args)
    {
        if (args.Length != 1 || args[0] != "--north-topic20-interactive")
        {
            Console.Error.WriteLine("Interactive pilot requires explicit fixed argument");
            return 2;
        }
        if (WindowsIdentity.GetCurrent().User.Value != "S-1-5-18")
        {
            Console.Error.WriteLine("Refusing non-SYSTEM caller");
            return 3;
        }
        // Serialize simultaneous recovery calls before inspecting their
        // protected one-shell marker or creating a new SYSTEM process.
        Mutex gate = new Mutex(false, @"Global\NORTH_T20_SYSTEM_SHELL");
        bool gateAcquired = false;
        IntPtr source = IntPtr.Zero, target = IntPtr.Zero;
        ProcessInfo result = new ProcessInfo();
        try
        {
            try { gateAcquired = gate.WaitOne(0, false); }
            catch (AbandonedMutexException) { gateAcquired = true; }
            if (!gateAcquired)
                throw new InvalidOperationException("Another recovery launcher is active");
            if (File.Exists(Proof)) RetireExitedShellProof();
            int session = ExactActiveSession();
            if (!OpenProcessToken(Process.GetCurrentProcess().Handle,
                    TokenAllAccess, out source))
                throw Win32("OpenProcessToken");
            Enable(source, "SeTcbPrivilege");
            Enable(source, "SeAssignPrimaryTokenPrivilege");
            Enable(source, "SeIncreaseQuotaPrivilege");
            // Duplicate the CURRENT SYSTEM token, not Rickon's user token.
            if (!DuplicateTokenEx(source, TokenAllAccess, IntPtr.Zero, 2, 1, out target))
                throw Win32("DuplicateTokenEx");
            if (!SetTokenInformation(target, 12, ref session, sizeof(int)))
                throw Win32("SetTokenInformation(TokenSessionId)");
            string cmd = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Windows),
                                      @"System32\cmd.exe");
            StartupInfo startup = new StartupInfo {
                cb = Marshal.SizeOf(typeof(StartupInfo)), desktop = @"winsta0\default",
                title = "NORTH Topic20 SYSTEM", flags = 1, showWindow = 1
            };
            StringBuilder command = new StringBuilder(
                "\"" + cmd + "\" /k \"title NORTH_TOPIC20_SYSTEM & whoami\"");
            if (!CreateProcessAsUser(target, cmd, command, IntPtr.Zero, IntPtr.Zero,
                                    false, CreateNewConsole, IntPtr.Zero,
                                    @"C:\Windows\System32", ref startup, out result))
                throw Win32("CreateProcessAsUser");
            // The evidence directory is protected from Rickon's write access.
            File.WriteAllText(Proof, String.Format(
                "{{\"schema\":1,\"pid\":{0},\"session\":{1},\"user\":\"NORTH\\\\rickon.stark\",\"process\":\"cmd.exe\"}}",
                result.ProcessId, session), Encoding.ASCII);
            Console.WriteLine("NORTH_TOPIC20_INTERACTIVE_LAUNCH=PASS PID=" +
                              result.ProcessId + " SESSION=" + session);
            return 0;
        }
        catch (Exception error)
        {
            Console.Error.WriteLine("NORTH_TOPIC20_INTERACTIVE_LAUNCH=FAIL " + error);
            return 1;
        }
        finally
        {
            if (gateAcquired) gate.ReleaseMutex();
            gate.Dispose();
            if (result.Thread != IntPtr.Zero) CloseHandle(result.Thread);
            if (result.Process != IntPtr.Zero) CloseHandle(result.Process);
            if (target != IntPtr.Zero) CloseHandle(target);
            if (source != IntPtr.Zero) CloseHandle(source);
        }
    }
}
