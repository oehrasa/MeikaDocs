"""Compatibility facade: the code lives in meikadocs.engine.repair."""
import meikadocs.engine.repair as _module

# re-export every name the old module exposed (public and private)
globals().update({name: value for name, value in vars(_module).items()
                  if not name.startswith("__")})
