@echo off
cd /d C:\Users\Administrator\Desktop\ngo_accounting_v7
set DIRECT_URL=postgresql://postgres.qlwpckqzsispkjmcjzyj:TempPass2026ABC@aws-0-eu-west-1.pooler.supabase.com:5432/postgres
python setup_user.py
pause
