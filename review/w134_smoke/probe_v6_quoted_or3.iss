[Setup]
AppId={{AAAAAAAA-0000-0000-0000-000000000013}
AppName=TasksExprTest
AppVersion=0.0.1
DefaultDirName={autopf}\TasksExprTest
OutputDir=.
OutputBaseFilename=tasks_expr_test_V
PrivilegesRequired=lowest

[Tasks]
Name: "t1"; Description: "t1"
Name: "t2"; Description: "t2"
Name: "t3"; Description: "t3"

[Registry]
Root: HKCU; Subkey: "Software\TasksExprTest\v6"; ValueName: "x"; ValueData: "1"; Tasks: "t1 or t2 or t3"
