"""Typed Qt editors for workflow parameters and nested scientific settings."""

from copy import deepcopy

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QVBoxLayout, QWidget)

from .matrix_editor import MatrixEditor
from .numeric_input import integer_field, real_field
from .scalar_expression import constant_value
from .validation import invalid
from .workflow_application import MAX_DOCUMENT_BYTES
from .workflow_fields import Choice, ComplexGrid, Optional, Sequence, Variant, initial


_LABELS = {
    'length': 'Longitud de la DFT N (puntos)', 'centered': 'Centrar el eje de frecuencia',
    'phase_reference': 'Referencia de fase', 'restore_origin': 'Restaurar índice inicial',
    'alignment': 'Alinear registros', 'start': 'Frecuencia angular inicial', 'stop': 'Frecuencia angular final',
    'count': 'Cantidad de puntos o muestras', 'kind': 'Tipo', 'taps': 'Longitud FIR (coeficientes)',
    'factor': 'Factor de amplitud', 'offset': 'Desplazamiento de amplitud',
    'symmetric': 'Malla simétrica', 'repeat': 'Repetir la ventana cada L muestras',
    'alpha': 'Fracción de coseno α', 'nw': 'Semiancho de banda × longitud NW',
    'attenuation_db': 'Atenuación de lóbulos (dB)',
    'f1_rad': 'Primer corte (rad/muestra)', 'f2_rad': 'Segundo corte (rad/muestra)', 'window': 'Ventana',
    'beta': 'β de Kaiser', 'sample_period_s': 'Período de muestreo (s)', 'mode': 'Modo',
    'design': 'Diseño de adaptación', 'method': 'Método', 'frequency_hz': 'Frecuencia (Hz)',
    'source_ohm': 'Resistencia de fuente (Ω)', 'load_ohm_pairs': 'Impedancia de carga (Ω)',
    'load_ohm': 'Impedancia de carga (Ω)', 'frequencies_hz': 'Rejilla de frecuencias (Hz)',
    'velocity_factor': 'Factor de velocidad', 'solution': 'Índice de solución (desde 0)',
    'renormalize_internal': 'Renormalizar las referencias internas', 'link': 'Presupuesto RF',
    'transmitted_dbm': 'Potencia transmitida (dBm)', 'carrier_hz': 'Portadora (Hz)',
    'bandwidth_hz': 'Ancho de banda (Hz)', 'flat_bandwidth_hz': 'Ancho de banda plana (Hz)',
    'max_relative_variation': 'Variación compleja relativa máxima', 'propagation': 'Propagación',
    'gain_db': 'Ganancia (dB)', 'loss_db': 'Pérdida (dB)', 'noise_figure_db': 'Figura de ruido (dB)',
    'shadow_std_db': 'Desviación de sombra (dB)', 'source_temperature_k': 'Temperatura de fuente (K)',
    'temperature_k': 'Temperatura física (K)', 'required_snr_db': 'SNR requerida (dB)',
    'tx_antenna_dbi': 'Ganancia de antena TX (dBi)', 'rx_antenna_dbi': 'Ganancia de antena RX (dBi)',
    'transmit_stages': 'Etapas de transmisión', 'receive_stages': 'Etapas de recepción',
    'distance_m': 'Distancia (m)', 'reference_distance_m': 'Distancia de referencia (m)',
    'reference_loss_db': 'Pérdida de referencia (dB)', 'exponent': 'Exponente de pérdida',
    'specification': 'Configuración del enlace', 'bit_count': 'Cantidad de bits', 'order': 'Orden',
    'symbol_rate_hz': 'Tasa de símbolos (símbolos/s)', 'constellation': 'Constelación', 'pulse': 'Pulso',
    'normalization': 'Normalización', 'labeling': 'Mapeo de bits', 'rotation_rad': 'Rotación (rad)',
    'samples_per_symbol': 'Muestras por símbolo', 'span_symbols': 'Duración del pulso (símbolos)',
    'rolloff': 'Factor de roll-off', 'eb_n0_db': 'Eb/N₀ (dB)', 'synchronization': 'Sincronización',
    'sample_offset': 'Desplazamiento (muestras)', 'phase_rad': 'Fase (rad)', 'pilot_symbols': 'Símbolos de piloto',
    'duty': 'Fracción del período en alto (0 a 1)', 'expression': 'Fórmula en t (segundos)',
    'search_first': 'Primera muestra de búsqueda', 'search_last': 'Última muestra de búsqueda',
    'minimum_score': 'Puntuación mínima', 'minimum_margin': 'Margen mínimo', 'allow_padding': 'Permitir relleno de bits',
    'channel_pipeline': 'Cadena de canal', 'stages': 'Etapas', 'reference': 'Referencia de ruido',
    'level_db': 'Nivel (dB)', 'domain': 'Dominio', 'symbol_energy': 'Energía de símbolo',
    'bits_per_symbol': 'Bits por símbolo', 'signal_power': 'Potencia de la señal', 'paths': 'Trayectorias',
    'delay_samples': 'Retardo (muestras)', 'gain_real': 'Parte real de la ganancia',
    'gain_imag': 'Parte imaginaria de la ganancia', 'normalize_power': 'Normalizar potencia',
    'average_power': 'Potencia media', 'k_linear': 'Factor K lineal', 'los_phase_rad': 'Fase de línea directa (rad)',
    'max_doppler_hz': 'Doppler máximo (Hz)', 'sfo_ppm': 'Error de reloj (ppm)', 'linewidth_hz': 'Ancho de línea (Hz)',
    'q_gain_db': 'Ganancia Q relativa a I (dB)', 'q_phase_rad': 'Error angular de Q (rad)', 'dc_i': 'DC en I',
    'dc_q': 'DC en Q', 'tones': 'Tonos', 'amplitude': 'Amplitud', 'center_hz': 'Frecuencia central (Hz)',
    'power': 'Potencia de interferencia', 'sir_db': 'SIR (dB)', 'sinr_db': 'SINR (dB)',
    'noise_snr_db': 'SNR del ruido (dB)', 'noise_seed': 'Semilla del ruido',
    'role': 'Registro para recuperar', 'resistance_ohm': 'Resistencia (Ω)', 'capacitance_f': 'Capacidad (F)',
    'period_s': 'Período de muestreo (s)', 'formats': 'Formatos IQ', 'input': 'Entrada', 'output': 'Salida',
    'coefficient': 'Coeficiente', 'state': 'Estado', 'product': 'Producto', 'accumulator': 'Acumulador',
    'integer_bits': 'Bits enteros', 'fractional_bits': 'Bits fraccionarios', 'signed': 'Con signo',
    'rounding': 'Redondeo', 'structure': 'Realización', 'overflow': 'Desborde', 'initial': 'Estado inicial',
    'tail': 'Ceros al final', 'keep_sections': 'Conservar secciones de segundo orden',
    'trace_states': 'Registrar traza de estados', 'operation': 'Método', 'poles': 'Polos objetivo',
    'q': 'Matriz Q', 'r': 'Matriz R', 'interpolation': 'Interpolación', 'separate': 'Separar componentes',
    'omega_rad': 'Frecuencias angulares', 'family': 'Familia', 'channel': 'Canal (desde 1)',
    'component': 'Componente', 'parameters': 'Parámetros', 'mean': 'Media', 'std': 'Desviación estándar',
    'seed': 'Semilla', 'origin': 'Índice inicial', 'rate_hz': 'Frecuencia de muestreo (Hz)',
    'amplitude_units': 'Unidad de amplitud', 'estimator': 'Estimador', 'trials': 'Ensayos por observación',
    'confidence': 'Nivel de confianza (entre 0 y 1)', 'iid': 'Observaciones independientes',
    'rate': 'Frecuencia de muestreo (Hz)', 'segment': 'Longitud del segmento (muestras)', 'overlap': 'Solape (muestras)',
    'remove_mean': 'Quitar la media', 'sidedness': 'Lateralidad', 'samples': 'Cantidad de muestras',
    'replicas': 'Réplicas', 'batch': 'Réplicas por bloque', 'metric': 'Estadístico', 'block_length': 'Longitud del bloque',
    'low': 'Extremo inferior', 'high': 'Extremo superior', 'probabilities': 'Probabilidades',
    'successes': 'Éxitos', 'population': 'Tamaño poblacional', 'draws': 'Extracciones', 'shape': 'Forma',
    'scale': 'Escala', 'ratio': 'Relación de amplitudes', 'log_mean': 'Media en escala logarítmica',
    'log_std': 'Desviación en escala logarítmica', 'df': 'Grados de libertad',
    'df_num': 'Grados de libertad del numerador', 'df_den': 'Grados de libertad del denominador', 'location': 'Ubicación',
}


def _label(name):
    if name in _EXPERIMENTAL_LABELS:
        return _EXPERIMENTAL_LABELS[name]
    return _LABELS.get(name, name.replace('_', ' ').capitalize())


_EXPERIMENTAL_LABELS = {
    'experiment': 'Ajustes de B', 'frequency_reference': 'Referencia de frecuencia',
    'amplitude_reference': 'Referencia de amplitud', 'time_shift_s': 'Sumar al tiempo de B (s)',
    'clock_ppm': 'Corrección de la tasa de B (ppm)', 'frequency_shift_hz': 'Traslado adicional de B (Hz)',
    'sample_rate_hz': 'Tasa de muestreo (Hz)', 'first_index': 'Primer índice n₀', 'start_s': 'Tiempo de n₀ (s)',
    'representation': 'Representación', 'units': 'Unidad de amplitud',
    'first_sample': 'Desplazamiento inicial (muestras)', 'stop_sample': 'Desplazamiento final excluido',
    'end_frequency_hz': 'Frecuencia final (Hz)', 'exponential_rate_per_s': 'Tasa exponencial (1/s)',
    'gaussian_center_s': 'Centro de la envolvente (s)', 'gaussian_sigma_s': 'Desvío de la envolvente (s)',
    'pulse_start': 'Inicio del pulso (muestras)', 'pulse_width': 'Ancho de pulso (muestras)',
    'pulse_period': 'Período de pulsos (muestras)', 'phase_continuous': 'Conservar fase entre pulsos',
    'offset_hz': 'Frecuencia a trasladar (Hz)', 'up': 'Factor de expansión L', 'down': 'Factor de diezmado M',
    'phase': 'Fase del cambio de tasa (índice)', 'output_origin': 'Primer índice de salida',
    'flush': 'Incluir cola FIR', 'maximum_peaks': 'Máximo de picos', 'zero_component': 'Componente para cruces por cero',
    'target': 'Objetivo de normalización',
    'window_length': 'Longitud de ventana (muestras)', 'nfft': 'Puntos de FFT por ventana',
    'frame': 'Número de ventana (desde 1)', 'boundary': 'Tratamiento de extremos',
    'frequency_unit': 'Unidad de frecuencia', 'spectral_phase': 'Referencia de fase del espectro',
    'block_size': 'Muestras por bloque',
}


def _combo(spec, value):
    widget = QComboBox()
    widget.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    widget.setMinimumContentsLength(18)
    for item, label in spec.labels.items():
        widget.addItem(label, item)
    if value not in spec.labels:
        widget.addItem(str(value), value)
    widget.setCurrentIndex(widget.findData(value))
    widget.setEditable(spec.custom)
    return widget


def _complex_value(text):
    value = constant_value(text.replace('π', 'pi').replace('−', '-'))
    return [value.real, value.imag]


def _complex_editor(spec, value, label):
    def format_pair(pair):
        real, imag = pair
        return str(real) if not imag else f'{real}{imag:+}i'

    if spec.mode == 'scalar':
        box = QLineEdit(format_pair(value))
        box.setAccessibleName(label)

        def read():
            try:
                return _complex_value(box.text())
            except (ValueError, TypeError, SyntaxError) as exc:
                invalid(box, 'se requiere un número complejo finito.', str(exc))

        return box, read
    rows = [[pair] for pair in value] if spec.mode == 'vector' else value
    seed = ';'.join(','.join(format_pair(pair) for pair in row) for row in rows)
    fixed = ('Valor',) if spec.mode == 'vector' else ()
    box = MatrixEditor(seed, fixed_columns=fixed, maximum_rows=spec.dimension)
    box.columns.setMaximum(1 if fixed else spec.dimension)
    box.setAccessibleName(label)

    def read():
        if box.model.rows * box.model.columns * 6 > MAX_DOCUMENT_BYTES:
            invalid(box, 'la matriz supera el tamaño admitido por la definición.', 'Reducí filas o columnas.')
        result = []
        converted = {}
        for row in range(box.model.rows):
            cells = []
            for column in range(box.model.columns):
                index = box.model.index(row, column)
                try:
                    value = box.model.data(index) or '0'
                    if value not in converted:
                        converted[value] = _complex_value(value)
                    cells.append(converted[value])
                except (ValueError, TypeError, SyntaxError) as exc:
                    box.table.setCurrentIndex(index)
                    invalid(box, f'fila {row + 1}, columna {column + 1}.', str(exc))
            result.append(cells)
        return [line[0] for line in result] if fixed else result

    return box, read


class _SequenceEditor(QWidget):
    def __init__(self, spec, values, label):
        super().__init__()
        self.spec = spec
        self.values = deepcopy(list(values))
        self.index = -1
        self.reader = None
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.combo = QComboBox()
        self.combo.setAccessibleName(label)
        row.addWidget(self.combo, 1)
        for title, action in (('Añadir', self.add), ('Quitar', self.remove),
                              ('↑', lambda: self.move(-1)), ('↓', lambda: self.move(1))):
            button = QPushButton(title)
            button.setAccessibleName({'↑': 'Subir elemento', '↓': 'Bajar elemento'}.get(title, title + ' elemento'))
            button.clicked.connect(action)
            row.addWidget(button)
        self.box.addLayout(row)
        self.editor = None
        self.issue = QLabel()
        self.issue.setWordWrap(True)
        self.issue.setTextFormat(Qt.TextFormat.PlainText)
        self.box.addWidget(self.issue)
        self.combo.currentIndexChanged.connect(self.select)
        self.rebuild(0 if self.values else -1)

    def sync(self):
        if self.reader is not None:
            self.values[self.index] = self.reader()

    def try_sync(self):
        try:
            self.sync()
        except ValueError as exc:
            self.issue.setText(str(exc))
            return False
        self.issue.clear()
        return True

    def rebuild(self, index):
        with QSignalBlocker(self.combo):
            self.combo.clear()
            for number in range(len(self.values)):
                self.combo.addItem(f'Elemento {number + 1}')
            self.combo.setCurrentIndex(index)
        self.mount(index)

    def mount(self, index):
        if self.editor is not None:
            self.box.removeWidget(self.editor)
            self.editor.hide()
            self.editor.deleteLater()
        self.index = index
        self.editor = self.reader = None
        if index >= 0:
            self.editor, self.reader = _build(self.spec.field, self.values[index], f'Elemento {index + 1}')
            self.box.insertWidget(1, self.editor)

    def select(self, index):
        if self.try_sync():
            self.mount(index)
        else:
            with QSignalBlocker(self.combo):
                self.combo.setCurrentIndex(self.index)

    def add(self):
        if self.try_sync():
            self.values.append(deepcopy(initial(self.spec.field)))
            self.rebuild(len(self.values) - 1)

    def remove(self):
        if self.index >= 0:
            self.values.pop(self.index)
            self.issue.clear()
            self.rebuild(min(self.index, len(self.values) - 1))

    def move(self, direction):
        target = self.index + direction
        if self.index >= 0 and 0 <= target < len(self.values) and self.try_sync():
            self.values.insert(target, self.values.pop(self.index))
            self.rebuild(target)

    def value(self):
        self.sync()
        return deepcopy(self.values)


_ADVANCED_FIELDS = {'phase_reference','renormalize_internal','keep_sections','trace_states',
                    'flush','output_origin','maximum_peaks','search_first','search_last',
                    'minimum_score','minimum_margin','allow_padding','block_size'}


def _mapping(spec, value, *, compact=False):
    widget = QWidget()
    grid = QFormLayout(widget)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
    advanced = QWidget()
    advanced_rows = QFormLayout(advanced)
    advanced_rows.setContentsMargins(0,0,0,0)
    advanced_rows.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
    readers = {}
    for name, field in spec.items():
        if name in ('schema', 'external_input') or name == 'operation' and field == 'simulate':
            continue
        label = _label(name)
        rows = advanced_rows if compact and name in _ADVANCED_FIELDS else grid
        control, reader = _build(field, value.get(name, initial(field)), label)
        control.setAccessibleName(label)
        if isinstance(field, (dict, Variant, Optional, Sequence)) or isinstance(field, ComplexGrid) and field.mode != 'scalar':
            group = QGroupBox(label)
            layout = QVBoxLayout(group)
            layout.addWidget(control)
            rows.addRow(group)
        else:
            rows.addRow(label, control)
            rows.labelForField(control).setBuddy(control)
        readers[name] = (field, reader)
    if advanced_rows.rowCount():
        toggle = QPushButton('Opciones avanzadas')
        toggle.setCheckable(True)
        toggle.toggled.connect(advanced.setVisible)
        advanced.hide()
        grid.addRow(toggle)
        grid.addRow(advanced)
    else:
        advanced.deleteLater()

    def read():
        result = deepcopy(value)
        for name, (field, reader) in readers.items():
            current = reader()
            if current is None and isinstance(field, Optional) and field.omit:
                result.pop(name, None)
            elif name in value or current != initial(field):
                result[name] = current
        return result

    return widget, read


def _variant(spec, value, label):
    widget = QWidget()
    box = QVBoxLayout(widget)
    box.setContentsMargins(0, 0, 0, 0)
    selected = (value.get(spec.selector, spec.choices.default) if spec.selector is not None else
                'passive' if 'loss_db' in value else spec.choices.default)
    select = _combo(spec.choices, selected)
    select.setAccessibleName(_label(spec.selector) if spec.selector else label)
    box.addWidget(select)
    body, read_body = _mapping(spec.branches[selected], value)
    box.addWidget(body)
    cache = {}

    def read():
        settings = read_body()
        return {**settings, spec.selector: selected} if spec.selector is not None else settings

    def change():
        nonlocal selected, body, read_body
        previous = selected
        try:
            cache[selected] = read()
        except ValueError:
            with QSignalBlocker(select):
                select.setCurrentIndex(select.findData(selected))
            return
        selected = select.currentData()
        body.hide()
        box.removeWidget(body)
        body.deleteLater()
        branch = spec.branches[selected]
        saved = dict(cache.get(selected, initial(branch)))
        for name, field in branch.items():
            if spec.branches[previous].get(name) == field:
                if name in cache[previous]:
                    saved[name] = cache[previous][name]
                else:
                    saved.pop(name, None)
        body, read_body = _mapping(branch, saved)
        box.addWidget(body)

    select.currentIndexChanged.connect(change)
    return widget, read


def _build(spec, value, label):
    if isinstance(spec, Choice):
        widget = _combo(spec, value)

        def read_choice():
            if spec.custom and widget.currentText() != widget.itemText(widget.currentIndex()):
                return widget.currentText().strip()
            return widget.currentData()

        return widget, read_choice
    if isinstance(spec, Optional):
        widget = QWidget()
        box = QVBoxLayout(widget)
        box.setContentsMargins(0, 0, 0, 0)
        use = QCheckBox('Indicar valor')
        use.setAccessibleName('Indicar ' + label)
        use.setChecked(value is not None)
        control, read = _build(spec.field, initial(spec.field) if value is None else value, label)
        control.setAccessibleName(label)
        control.setVisible(use.isChecked())
        use.toggled.connect(control.setVisible)
        box.addWidget(use)
        box.addWidget(control)
        return widget, lambda: read() if use.isChecked() else None
    if isinstance(spec, Sequence):
        widget = _SequenceEditor(spec, value, label)
        return widget, widget.value
    if isinstance(spec, ComplexGrid):
        return _complex_editor(spec, value, label)
    if isinstance(spec, Variant):
        return _variant(spec, value, label)
    if isinstance(spec, dict):
        return _mapping(spec, value)
    if type(spec) is bool:
        widget = QCheckBox()
        widget.setChecked(value)
        return widget, widget.isChecked
    widget = QLineEdit(str(value))
    widget.setAccessibleName(label)
    if type(spec) is int:
        return widget, lambda: integer_field(widget)
    if type(spec) is float:
        return widget, lambda: real_field(widget)
    return widget, lambda: widget.text()


def parameter_editor(spec, values, *, compact=False):
    """Return a widget and a reader that keeps untouched optional document fields."""
    return _mapping(spec,values,compact=compact) if isinstance(spec,dict) else _build(spec,values,'Parámetros de la etapa')
