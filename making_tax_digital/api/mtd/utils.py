class Utils:
    @staticmethod
    def to_bool(value):
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.lower() == 'true'
        return bool(value)  # fallback (e.g., numbers)