// Minimal deadline-aware Windows IO for Windows PowerShell 5.1 and pwsh.
using System;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.IO.Pipes;
using System.IO.Ports;
using System.Threading;
using System.Threading.Tasks;

namespace YiDebug {
    public sealed class Transport : IDisposable {
        private SerialPort serial;
        private NamedPipeClientStream pipe;
        private Process ssh;
        private Stream input, output;

        private static ProcessStartInfo SshStart(string address, int port, string key, string pins) {
            string system = Environment.Is64BitOperatingSystem && !Environment.Is64BitProcess
                ? "Sysnative" : "System32";
            string exe = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Windows),
                                      system, "OpenSSH", "ssh.exe");
            // PowerShell validated canonical IPv4, local slash-normalized paths
            // (no quotes or control characters). The inner escaped quotes group
            // a single filename inside OpenSSH's own -o configuration parser.
            string args = "-F none -4 -T -a -x -o BatchMode=yes -o IdentitiesOnly=yes" +
                " -o IdentityAgent=none -o PreferredAuthentications=publickey" +
                " -o PubkeyAuthentication=yes -o PasswordAuthentication=no -o KbdInteractiveAuthentication=no" +
                " -o ClearAllForwardings=yes -o ProxyCommand=none -o ProxyJump=none" +
                " -o StrictHostKeyChecking=yes -o VerifyHostKeyDNS=no -o UpdateHostKeys=no" +
                " -o \"GlobalKnownHostsFile=\\\"" + pins + "\\\"\"" +
                " -o \"UserKnownHostsFile=\\\"" + pins + "\\\"\"" +
                " -i \"" + key + "\" -p " + port.ToString(CultureInfo.InvariantCulture) +
                " -l root " + address + " yid1";
            var start = new ProcessStartInfo(exe, args);
            start.UseShellExecute = false;
            start.CreateNoWindow = true;
            start.RedirectStandardInput = start.RedirectStandardOutput = start.RedirectStandardError = true;
            start.EnvironmentVariables["SSH_ASKPASS_REQUIRE"] = "never";
            return start;
        }

        public static Transport OpenSsh(string address, int port, string key, string pins) {
            var t = new Transport();
            try {
                t.ssh = Process.Start(SshStart(address, port, key, pins));
                t.input = t.ssh.StandardOutput.BaseStream;
                t.output = t.ssh.StandardInput.BaseStream;
                // Discard diagnostics separately; never buffer arbitrary stderr
                // or let a full stderr pipe deadlock the protocol.
                t.ssh.StandardError.BaseStream.CopyToAsync(Stream.Null);
                return t;
            } catch { t.Dispose(); throw; }
        }
        public static Transport Open(string name, bool testPipe, int ms) {
            var t = new Transport();
            if (testPipe) {
                t.pipe = new NamedPipeClientStream(".", name, PipeDirection.InOut, PipeOptions.Asynchronous);
                try { t.pipe.Connect(ms); } catch { t.Dispose(); throw; }
            } else {
                t.serial = new SerialPort(name, 115200, Parity.None, 8, StopBits.One);
                t.serial.Handshake = Handshake.None;
                t.serial.DtrEnable = true;
                // SerialPort.Open has no managed timeout. The worker owns disposal
                // on failure or if the caller abandons an unfinished open.
                int owner = 0;
                var open = Task.Run(() => {
                    try { t.serial.Open(); }
                    catch { t.Dispose(); throw; }
                    if (Interlocked.CompareExchange(ref owner, 1, 0) == 2) t.Dispose();
                });
                if (!open.Wait(ms)) {
                    if (Interlocked.Exchange(ref owner, 2) == 1) t.Dispose();
                    throw new TimeoutException("Serial open deadline");
                }
            }
            return t;
        }
        private async Task WriteRequest(byte[] data) {
            var dest = output ?? pipe;
            await dest.WriteAsync(data, 0, data.Length).ConfigureAwait(false);
            if (output != null) await dest.FlushAsync().ConfigureAwait(false);
        }
        public void Write(byte[] data, int ms) {
            if (serial != null) {
                serial.WriteTimeout = ms;
                serial.Write(data, 0, data.Length);
            } else if (!WriteRequest(data).Wait(ms)) {
                throw new TimeoutException("Transport write deadline");
            }
        }
        public int Read(byte[] data, int ms) {
            if (serial != null) {
                serial.ReadTimeout = ms;
                return serial.Read(data, 0, data.Length);
            }
            var r = (input ?? pipe).ReadAsync(data, 0, data.Length);
            if (!r.Wait(ms)) throw new TimeoutException("Transport read deadline");
            return r.Result;
        }
        public int WaitForSshExit(int ms) {
            if (!ssh.WaitForExit(ms)) throw new TimeoutException("SSH exit deadline after stop ACK");
            return ssh.ExitCode;
        }
        public void Dispose() {
            if (ssh != null) {
                try {
                    if (!ssh.HasExited) ssh.Kill();
                    ssh.WaitForExit(250);
                } catch (InvalidOperationException) { /* exited concurrently */ }
                finally {
                    if (input != null) input.Dispose();
                    if (output != null) output.Dispose();
                    ssh.StandardError.Dispose();
                    ssh.Dispose();
                }
            }
            if (pipe != null) pipe.Dispose();
            if (serial != null) {
                // Driver cleanup may block on unplug; never wait indefinitely.
                Task.Run(() => serial.Dispose()).Wait(250);
            }
        }
    }
}
