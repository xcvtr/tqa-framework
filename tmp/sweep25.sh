cd /home/user/projects/tqa-f
FB_ENTRY=both /home/user/venvs/tqa/main/bin/python3 /home/user/projects/tqa-f/tmp/sw25_20_3.py > /home/user/projects/tqa-f/tmp/sw25_20_3.log 2>&1 &
FB_ENTRY=both /home/user/venvs/tqa/main/bin/python3 /home/user/projects/tqa-f/tmp/sw25_20_5.py > /home/user/projects/tqa-f/tmp/sw25_20_5.log 2>&1 &
FB_ENTRY=both /home/user/venvs/tqa/main/bin/python3 /home/user/projects/tqa-f/tmp/sw25_25_3.py > /home/user/projects/tqa-f/tmp/sw25_25_3.log 2>&1 &
FB_ENTRY=both /home/user/venvs/tqa/main/bin/python3 /home/user/projects/tqa-f/tmp/sw25_25_5.py > /home/user/projects/tqa-f/tmp/sw25_25_5.log 2>&1 &
wait
echo DONE
