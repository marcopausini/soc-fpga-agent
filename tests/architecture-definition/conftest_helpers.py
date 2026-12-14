def marks_width_fault(fx):
    fx.add("system", {"id": "PRMWD2", "kind": "parameter", "text": "Other width", "value": {"v": "24"}, "unit": "bits",
                      "source": fx.item("PRMWID")["source"]})
    fx.node("STROUT")["signals"]["GAINDL"][0]["width"] = "PRMWD2"
