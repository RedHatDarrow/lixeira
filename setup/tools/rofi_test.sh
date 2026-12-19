sleep 5
for pid in $(pgrep -f '[r]ofi'); do
  echo "===== PID $pid ====="
  ps -p "$pid" -o pid=,ppid=,comm=,args=
  echo "Cgroup:"
  cat "/proc/$pid/cgroup"
  echo
done
