# Canonical commands. The test target is NOT a convenience wrapper — it is the
# only invocation that reproduces the repo's own gate. See docs/TESTING.md.

.PHONY: test test-quick lint

# The authoritative gate. Both parts are load-bearing:
#   env -u PYTHONPATH  -- the Hermes session exports a PYTHONPATH pointing at a
#                         Python 3.14 site-packages; /usr/bin/python3 is 3.9.6 and
#                         crashes at pytest startup with
#                         "ImportError: cannot import name 'TypeAlias' from 'typing'".
#   /usr/bin/python3   -- 3.9.6. The repo venv is 3.12, where `filterwarnings = error`
#                         promotes a `utcfromtimestamp` DeprecationWarning to a
#                         failure (7 failures that are NOT defects of this tree).
test:
	env -u PYTHONPATH /usr/bin/python3 -m pytest

# Same gate, one file or directory. Usage: make test-quick T=tests/test_x.py
test-quick:
	env -u PYTHONPATH /usr/bin/python3 -m pytest $(T)

lint:
	/usr/bin/python3 -m py_compile $$(find src tools -name '*.py')
