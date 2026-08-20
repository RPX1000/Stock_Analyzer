import sys, os

_venv_lib = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "lib")
if os.path.exists(_venv_lib):
    for _d in os.listdir(_venv_lib):
        _site = os.path.join(_venv_lib, _d, "site-packages")
        if os.path.isdir(_site) and _site not in sys.path:
            sys.path.insert(0, _site)

from gui import StockAnalyzerGUI

if __name__ == "__main__":
    app = StockAnalyzerGUI()
    app.run()
