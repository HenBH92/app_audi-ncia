if __name__ == "__main__":
    import sys

    if getattr(sys, "frozen", False):
        import velopack

        app = velopack.App().set_auto_apply_on_startup(False)
        if sys.platform == "win32":
            from atalhos_windows import atualizar_icone_atalhos

            app.on_after_install_fast_callback(lambda _: atualizar_icone_atalhos())
        app.run()
        if sys.platform == "win32":
            # O Velopack regrava os atalhos durante a atualização, antes de reabrir o app.
            atualizar_icone_atalhos()
    elif sys.platform == "win32":
        import ctypes

        from app_info import APP_ID

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)

    from gui import abrir_app

    abrir_app()
