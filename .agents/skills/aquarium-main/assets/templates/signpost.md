<!-- Template for AGENTS.md in a signpost folder on the host, when the project lives in WSL or in a Linux VM (SET-05,
aquarium-setup guide-finishing.md §10). Keep the lines for WSL or for the VM, fill in the <…> values, and write the
part "For you" in the working language. Beside it go only the pointer files of the user's AI tools and, on Windows, the
starter for VS Code. No code, no secrets, no copy of the project. -->
# <program>: the project is not in this folder

This folder is only a signpost. <program> lives in <WSL, distribution `<distro>` | the Linux VM `<host>`>:

| Where | Path |
| --- | --- |
| Linux | `/home/<user>/projects/<program>` |
| Windows Explorer (WSL only) | `\\wsl.localhost\<distro>\home\<user>\projects\<program>` |

## For you

Open the project where it lives and start your AI tool there:

- **VS Code:** double-click `Open <program>.cmd`, or run `code --remote wsl+<distro> /home/<user>/projects/<program>`
  (Linux VM: `code --remote ssh-remote+<host> /home/<user>/projects/<program>`).
- **A terminal:** `wsl -d <distro> --cd /home/<user>/projects/<program>` (Linux VM: `ssh <host>`, then
  `cd ~/projects/<program>`), then start your agent's command line there.

## For the agent

You were started in this signpost, not in the project. Create, change and build nothing here, and never copy the
project here: Docker, Git and `scripts/` work only in its Linux file system.

1. Tell the user in one sentence where the project lives, with the paths above.
2. Offer the way under "For you" that fits the tool they use, and wait for them.
3. Only if they want to stay in this tool and it can run commands in the project (`wsl -d <distro> --cd
   /home/<user>/projects/<program> -- <command>`, or over `ssh <host>`): work only that way, read the project's
   `AGENTS.md` and follow it from its first action.
