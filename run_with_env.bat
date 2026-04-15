@echo off
REM 自动激活虚拟环境并运行程序
cd /d d:\LiZhen\Github\md2resume
call venv\Scripts\activate
python .\md2resume_gui.py
pause