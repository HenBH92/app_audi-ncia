if __name__ == "__main__":
    import sys

    if getattr(sys, "frozen", False):
        import velopack

        velopack.App().set_auto_apply_on_startup(False).run()

    from gui import abrir_app

    abrir_app()
