#!/usr/bin/env bash
# usage: launch.sh <folder> <model>
cd "$(dirname "$0")/$1" && nohup devin --model "$2" --permission-mode smart --prompt-file .devin/start.txt > devin.log 2>&1 &
echo "launched $1 ($2) pid $!"
