import io
p = r"review\w248_exe_check.py"
s = io.open(p, encoding="utf-8").read()
s = s.replace("W248：1.4.2 独立产物目录 dist_142（dist_141 / 1.4.1 旧包原样留档）",
              "W259：1.4.3 独立产物目录 dist_143（dist_141/142 旧包原样留档）")
s = s.replace('dist_142', 'dist_143')
s = s.replace('QingshiSetup-1.4.2.exe', 'QingshiSetup-1.4.3.exe')
s = s.replace('版本资源 1.4.2.0', '版本资源 1.4.3.0')
s = s.replace('1.4.2.0', '1.4.3.0')
s = s.replace('check("brand 符号含「1.4.2」", in_blob(brand_blob, "1.4.2"))',
              'check("brand 符号含「1.4.3」", in_blob(brand_blob, "1.4.3"))')
s = s.replace('check("brand 符号不含「1.4.1」", not in_blob(brand_blob, "1.4.1"))',
              'check("brand 符号不含「1.4.2」", not in_blob(brand_blob, "1.4.2"))')
s = s.replace('for s in ["floatBatch", "floatEdit"]:', 'for s in ["floatBatch", "floatEdit", "btn_float_batch", "btn_float_edit"]:')
# W259 新增符号
s = s.replace('''        v_142 = [''', '''        v_142 = [
            "_InfoRows",                                    # W259 信息卡两列行对齐
            "setColumnMinimumWidth",                        # W259 标签列同宽''')
s = s.replace('''        except Exception as exc:  # noqa: BLE001
            check("design.theme_switch 模块在包内", False, repr(exc))''',
'''        except Exception as exc:  # noqa: BLE001
            check("design.theme_switch 模块在包内", False, repr(exc))
        # --- W259（1.4.3）：样式基线收口新增符号 ---
        try:
            tb_blob = to_bytes(blob("design.titlebar"))
            check("design.titlebar 模块在包内", len(tb_blob) > 100,
                  "%d bytes" % len(tb_blob))
            check("titlebar 符号含 apply_titlebar_button",
                  in_blob(tb_blob, "apply_titlebar_button")
                  and in_blob(tb_blob, "titlebar_button_qss"))
        except Exception as exc:  # noqa: BLE001
            check("design.titlebar 模块在包内", False, repr(exc))
        w259_eui = ["apply_titlebar_button", "_style_title_bar"]
        for s in w259_eui:
            check("editor_ui 1.4.3 符号含「%s」" % s, in_blob(eui_blob, s))
        for s in ["_InfoRows", "setColumnMinimumWidth", "aboutLockup"]:
            check("viewer/brand 1.4.3 符号含「%s」" % s,
                  in_blob(v_blob, s) or in_blob(to_bytes(blob("brand")), s))''')
io.open(r"review\w259_exe_check.py", "w", encoding="utf-8", newline="\n").write(s)
print("written")
