import frappe
import time

def to_bool(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.lower() == 'true'
    return False

class ProgressPublisher:
    def __init__(self, total_steps: int, title: str = '', delay_threshold_in_second: float = 2.5, artificial_delay_in_second: float = 2.0):
        self.total_steps = total_steps
        self.title = title
        self.step = 0
        self.delay_threshold_in_second = delay_threshold_in_second
        self.artificial_delay_in_second = artificial_delay_in_second
        self._current_step_start = None

    def start_step(self, description: str = ''):
        self._current_step_start = time.time()
        self._publish_progress(description)

    def end_step(self):
        if self._current_step_start is None:
            return
        elapsed = time.time() - self._current_step_start
        # Add artificial delay for smoother UX on fast steps
        if elapsed < self.delay_threshold_in_second:
            time.sleep(self.artificial_delay_in_second)

        self.step += 1
        self._current_step_start = None

    def _publish_progress(self, description: str):
        progress_percentage = (self.step * 100) / self.total_steps
        # Avoid showing empty progress bar at the beginning
        if progress_percentage < 3:
            progress_percentage = 3
        frappe.publish_progress(progress_percentage, title=self.title, description=description)

    def complete(self):
        frappe.publish_progress(100, title=self.title, description="")