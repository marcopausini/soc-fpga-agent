import json, sys
json.dump({"parameters": {"W": 16, "SSR": 2},
           "streams": [{"port": "s_axis_tdata", "width": 32}, {"port": "m_axis_tdata", "width": 32}],
           "registers": [{"name": "GAIN", "offset": 0}],
           "stages": [{"id": "input", "signed": True, "width": "W", "frac": 15},
                      {"id": "output", "signed": True, "width": "W", "frac": 15}]}, open(sys.argv[1], "w"))
