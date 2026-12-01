@echo off
setlocal
cd /d "%~dp0.."
if not exist data mkdir data
type nul > data\agent.stop
echo Stop requested. Agent will finish the current request safely.
