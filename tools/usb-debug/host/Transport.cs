// Minimal deadline-aware Windows IO for Windows PowerShell 5.1 and pwsh.
using System;
using System.IO;
using System.IO.Pipes;
using System.IO.Ports;
using System.Threading;
using System.Threading.Tasks;

namespace YiDebug {
    public sealed class Transport : IDisposable {
        private SerialPort serial;
        private NamedPipeClientStream pipe;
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
        public void Write(byte[] data, int ms) {
            if (serial != null) {
                serial.WriteTimeout = ms;
                serial.Write(data, 0, data.Length);
            } else if (!pipe.WriteAsync(data, 0, data.Length).Wait(ms)) {
                throw new TimeoutException("Pipe write deadline");
            }
        }
        public int Read(byte[] data, int ms) {
            if (serial != null) {
                serial.ReadTimeout = ms;
                return serial.Read(data, 0, data.Length);
            }
            var r = pipe.ReadAsync(data, 0, data.Length);
            if (!r.Wait(ms)) throw new TimeoutException("Pipe read deadline");
            return r.Result;
        }
        public void Dispose() {
            if (pipe != null) pipe.Dispose();
            if (serial != null) {
                // Driver cleanup may block on unplug; never wait indefinitely.
                Task.Run(() => serial.Dispose()).Wait(250);
            }
        }
    }
}
