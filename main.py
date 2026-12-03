if __name__ == "__main__":
    import sys

    if getattr(sys, "frozen", False):
        import velopack

        velopack.App().set_auto_apply_on_startup(False).run()
    elif sys.platform == "win32":
        import ctypes

        from app_info import APP_ID

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)

    from gui import abrir_app

    abrir_app()
