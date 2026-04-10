from django.apps import AppConfig


class MainConfig(AppConfig):
    name = 'main'

    # warm starting ml model and feature caches so first request isnt slow
    def ready(self):
        import threading
        threading.Thread(target=self._warm_caches, daemon=True).start()

    def _warm_caches(self):
        try:
            from main.services.ml_models import _get_trained_models
            from main.services.data_service import _load_feature_cache
            _get_trained_models()
            _load_feature_cache()
        except Exception:
            pass