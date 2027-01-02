"""Bounded serial transactions in the isolated instrument process."""
import struct
from time import monotonic

if __package__:
    from .driver_wire import DriverError
else:
    from driver_wire import DriverError


BAUD_RATES = (9600, 19200, 38400, 57600, 115200, 230400, 460800, 921600)


def serial_api():
    try:
        import serial
        from serial.tools import list_ports
    except ImportError as error:
        raise DriverError('missing_driver', 'Falta el componente serie de SignalLab. Repará la instalación.') from error
    return serial, list_ports


def ports():
    _, list_ports = serial_api()
    return [[p.device, p.description or 'Puerto serie'] for p in sorted(list_ports.comports(), key=lambda p: p.device)]


def validate(model, start, stop, points):
    if model not in ('tinysa', 'nanovna', 'v2'):
        raise ValueError('Elegí un modelo de instrumento compatible.')
    maximum = 290 if model == 'tinysa' else 101 if model == 'nanovna' else 401
    if type(points) is not int or not 2 <= points <= maximum:
        raise ValueError(f'El barrido admite entre 2 y {maximum} puntos.')
    if type(start) is not int or type(stop) is not int or not 0 < start < stop <= 6_000_000_000:
        raise ValueError('Indicá frecuencias enteras en Hz, entre 1 Hz y 6 GHz, con inicio menor al final.')
    if stop - start < points - 1:
        raise ValueError('Aumentá el intervalo o reducí los puntos para que el paso sea de al menos 1 Hz.')
    if model == 'v2' and (stop - start) % (points - 1):
        raise ValueError('El paso del VNA debe ser entero en Hz. Ajustá el final o la cantidad de puntos.')


def read(link, count, *, prompt=False):
    deadline = monotonic() + 20
    data = bytearray()
    while len(data) < count and monotonic() < deadline:
        data.extend(link.read(min(count - len(data), max(1, link.in_waiting))))
        if prompt:
            for marker in (b'ch>', b'tinySA>'):
                if data.rstrip().endswith(marker):
                    return bytes(data).rstrip()[:-len(marker)].strip()
    if not prompt and len(data) == count:
        return bytes(data)
    raise DriverError('timeout', 'Respuesta incompleta del equipo. Revisá el puerto, el modelo y la duración del barrido.')


def shell(link, command):
    link.write(command.encode('ascii') + b'\r')
    response = read(link, 65536, prompt=True)
    lines = response.decode('ascii').splitlines()
    if lines and lines[0].strip() == command:
        lines.pop(0)
    return '\n'.join(lines)


def ascii_scan(link, model, start, stop, points):
    shell(link, '')
    identity = shell(link, 'info')
    if model not in identity.lower():
        raise ValueError('El equipo conectado no coincide con el modelo elegido.')
    if model == 'tinysa':
        answer = shell(link, 'mode low input')
        if answer.strip() and answer.strip().lower() != 'low input':
            raise ValueError('El tinySA no confirmó la entrada de baja frecuencia.')
    mask = 3 if model == 'tinysa' else 7
    reply = shell(link, f'scan {start} {stop} {points} {mask}')
    return identity[:256], reply.encode('ascii')


def binary_scan(link, start, stop, points):
    link.write(bytes(8) + b'\x0d')
    if read(link, 1) != b'2':
        raise ValueError('El dispositivo no responde al protocolo VNA V2.')
    link.write(b'\x10\xf0\x10\xf1\x10\xf2\x10\xf3\x10\xf4')
    variant, protocol, hardware, major, minor = read(link, 5)
    if (variant, protocol) != (2, 1) or not hardware or major == 255:
        raise ValueError('El protocolo o el modo del equipo no permite medir con este adaptador.')
    link.write(struct.pack('<BBQBBQBBHBBH', 0x23, 0, start, 0x23, 16, (stop - start) // (points - 1),
                           0x21, 32, points, 0x21, 34, 1) + b'\x20\x30\x00')
    data = bytearray()
    for offset in range(0, points, 64):
        count = min(points - offset, 64)
        link.write(bytes([0x18, 0x30, count]))
        data.extend(read(link, 32 * count))
    return f'VNA V2 · HW {hardware} · FW {major}.{minor}', bytes(data)


def scan(port, model, start, stop, points, baud=115200):
    validate(model, start, stop, points)
    if type(baud) is not int or baud not in BAUD_RATES:
        raise ValueError('Elegí una velocidad serie compatible con el instrumento.')
    serial, _ = serial_api()
    if port not in {item[0] for item in ports()}:
        raise ValueError('El puerto serie ya no está disponible. Volvé a buscar puertos.')
    with serial.Serial(port, baud, timeout=.15, write_timeout=1) as link:
        link.reset_input_buffer()
        if model == 'v2':
            return binary_scan(link, start, stop, points)
        return ascii_scan(link, model, start, stop, points)
