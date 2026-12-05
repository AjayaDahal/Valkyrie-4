# Test-only Klipper module: a physical stand-in for the four docks and OptoTap sensors.
#
# It is loaded by run_sim.py into a scratch copy of Klipper that runs in batch mode (no
# hardware).  It is never installed on the printer.
#
#  - A tool is ON the shuttle or IN its dock.  The shuttle picks a tool up when, empty, it rises
#    to that tool's park position; it leaves the tool behind when it lowers out of the park
#    position.  That is how the StealthChanger pins and bushings behave.
#  - Each [tool_probe] reads "not triggered" only for the tool that is on the shuttle, like the
#    OptoTap boards do.
#  - Every g-code response and every pick-up / drop-off is appended to a JSON-lines log.
import json


class ValkyrieSim:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.mounted = config.getint('mounted_tool', 0, minval=-1)
        self.absent = config.getint('absent_tool', -1, minval=-1)   # a tool that is not in its dock
        self.log_path = config.get('log')
        self.tolerance = config.getfloat('tolerance', 0.05, above=0.)
        self.toolhead = None
        self.tools = {}
        open(self.log_path, 'w').close()
        self.printer.lookup_object('gcode').register_output_handler(
            lambda msg: self._emit('gcode', text=msg))
        self.printer.register_event_handler('klippy:mcu_identify', self._install)

    def _emit(self, kind, **data):
        with open(self.log_path, 'a') as log:
            log.write(json.dumps(dict(data, kind=kind, mounted=self.mounted)) + '\n')

    def _install(self):
        self.toolhead = self.printer.lookup_object('toolhead')
        for _, tool in self.printer.lookup_objects('tool'):
            if tool.tool_number >= 0:
                self.tools[tool.tool_number] = tool
        for _, tool_probe in self.printer.lookup_objects('tool_probe'):
            tool_probe.mcu_probe.query_endstop = (
                lambda print_time, number=tool_probe.tool: 0 if self.mounted == number else 1)
        real_move = self.toolhead.move

        def move(newpos, speed):
            start = list(self.toolhead.get_position())
            real_move(newpos, speed)        # raises "Move out of range" before anything changes
            self._after_move(start, list(newpos))
        self.toolhead.move = move

    def _park(self, tool):
        return [float(tool.params['params_park_%s' % axis]) for axis in 'xyz']

    def _after_move(self, start, end):
        tol = self.tolerance
        for number, tool in self.tools.items():
            px, py, pz = self._park(tool)
            at_xy = abs(end[0] - px) <= tol and abs(end[1] - py) <= tol
            if not at_xy:
                continue
            came_from_park = (abs(start[0] - px) <= tol and abs(start[1] - py) <= tol
                              and abs(start[2] - pz) <= tol)
            if self.mounted == -1 and number != self.absent and start[2] < pz - tol and end[2] >= pz - tol:
                self.mounted = number
                self._emit('pickup', tool=number, position=end[:3])
            elif self.mounted == number and came_from_park and end[2] < pz - 1.:
                self.mounted = -1
                self._emit('dropoff', tool=number, position=start[:3])


def load_config(config):
    return ValkyrieSim(config)
