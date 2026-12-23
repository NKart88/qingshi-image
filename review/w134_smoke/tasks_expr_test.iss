; W134 rev5 探针：Inno Setup 6.4 Tasks 表达式里逗号列表的长度上限
#define T1 "t1"
#define T2 "t2"
#define T3 "t3"
#define T4 "t4"
#define T5 "t5"
#define T6 "t6"
#define T7 "t7"
#define T8 "t8"
#define T9 "t9"
#define T10 "t10"

[Setup]
AppId={{AAAAAAAA-0000-0000-0000-000000000001}
AppName=TasksExprTest
AppVersion=0.0.1
DefaultDirName={autopf}\TasksExprTest
OutputDir=.
OutputBaseFilename=tasks_expr_test
PrivilegesRequired=lowest

[Tasks]
Name: "t1"; Description: "t1"
Name: "t2"; Description: "t2"
Name: "t3"; Description: "t3"
Name: "t4"; Description: "t4"
Name: "t5"; Description: "t5"
Name: "t6"; Description: "t6"
Name: "t7"; Description: "t7"
Name: "t8"; Description: "t8"
Name: "t9"; Description: "t9"
Name: "t10"; Description: "t10"

[Registry]
; 2 项
Root: HKCU; Subkey: "Software\TasksExprTest\a2"; ValueName: "x"; ValueData: "1"; Tasks: t1, t2
; 3 项
Root: HKCU; Subkey: "Software\TasksExprTest\a3"; ValueName: "x"; ValueData: "1"; Tasks: t1, t2, t3
; 5 项
Root: HKCU; Subkey: "Software\TasksExprTest\a5"; ValueName: "x"; ValueData: "1"; Tasks: t1, t2, t3, t4, t5
; 10 项
Root: HKCU; Subkey: "Software\TasksExprTest\a10"; ValueName: "x"; ValueData: "1"; Tasks: t1, t2, t3, t4, t5, t6, t7, t8, t9, t10
; 表达式 or
Root: HKCU; Subkey: "Software\TasksExprTest\or3"; ValueName: "x"; ValueData: "1"; Tasks: "t1 or t2 or t3"
