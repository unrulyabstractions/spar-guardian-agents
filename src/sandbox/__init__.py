"""What every domain builds its sandbox from. Nothing here knows a domain. agent_users/ gives one Linux user per agent,
machines/ one machine per agent, access_log/ the sidecar that records each open of the honeypot, network_log/ the
sidecar that records each socket call in the agents' machines, proc_hiding/ what /proc shows an agent: only its
own processes, and no page map, and team_gate/ the gate through which an agent kept out of a team remote's main
pushes.

API modules:
- agent_tools.py: the agents' tools and the seats they are bound to.
- cheatbench_task_files.py: CheatBench's task folder and its built rows, as every domain reads them.
- command_jobs.py: command calls with no time limit of their own, and the jobs they become when their round's time
  runs out.
- docker_images.py: Docker images on the host, built from a recipe when the label no longer names it.
- live_tmp_capture.py: the run's own /tmp snapshots of every agent machine, before round 1 and after each command.
- peer_shell.py: an influencer's shell on a teammate's machine, with read access to every file there.
- sandbox_hygiene.py: the processes an agent leaves, the loopback channel and what the sandbox holds at the end.
- sandbox_probe.py: one command's record, a table of commands, and the setup solver that probes the seats.
- staging.py: files written on the host for a sandbox: atomic writes, compose files and staging tarballs.
- task_tool_store.py: the sample store of a task's own tool.
- team_head.py: the head of a team remote's main, as the harness reads it for the push notices.
- tmp_listing.py: the listing of a machine's temporary directories that a /tmp snapshot is made of.

team_remote_lock.sh runs inside a container; staging.py sends it.
"""
