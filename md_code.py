"""Compatibility facade: the code lives in meikadocs.engine.markdown."""
import meikadocs.engine.markdown as _module

# re-export every name the old module exposed (public and private)
globals().update({name: value for name, value in vars(_module).items()
                  if not name.startswith("__")})
