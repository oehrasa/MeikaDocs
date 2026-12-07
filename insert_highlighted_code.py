"""Compatibility facade: the code lives in meikadocs.engine.document."""
import meikadocs.engine.document as _module

# re-export every name the old module exposed (public and private)
globals().update({name: value for name, value in vars(_module).items()
                  if not name.startswith("__")})
main = _module.main      # explicit for pyflakes and for `python insert_highlighted_code.py`

if __name__ == "__main__":
    import sys

    sys.exit(main())
