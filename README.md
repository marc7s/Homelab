# What is this project?
## What does it provide?
This project provides a way to provision a server running Proxmox for use in a homelab, that can have the following:
* A TrueNAS Scale instance
* Any docker containers of your choice, with Portainer to manage or monitor them. It has built in support for a development and production environment. Examples of what you could use them for:
  * Hosting static HTML or PHP websites
  * Cloudflare tunnels
  * Cloudflare DDNS
  * Running databases
* A Home Assistant instance
* A [Homepage](https://gethomepage.dev) dashboard for your homelab, which you can easily configure as a landing page with all the links you need to your different programs or machines, showing the status and health of your containers
* A [Gatus](https://github.com/TwiN/gatus) health dashboard that monitors your services and can alert you when something goes down

In short, you can define the containers, programs, virtual machines etc that you want to have on your server as code files, and then easily deploy it all to the server using this project.

## What do I need to create my homelab using this project?
A server running Proxmox is all you really need. You will also need a separate computer which will act as your Ansible control node. The Ansible controle node has to be a UNIX-like system, such as a Linux computer, Mac, or Windows using WSL. You can read the [official docs](https://docs.ansible.com/ansible/latest/installation_guide/intro_installation.html#control-node-requirements) if you are unsure. Installing Proxmox will be explained later in this guide, and for the server it could be a dedicated rack mounted server with enterprise parts or an old laptop, it all depends on what you have and what you need. One of the great things with this project is that if you start on some hardware to try it out, and later want to upgrade your homelab, you can redeploy your setup to a new machine using the tools this project provides.

## Why did I create it?
This project was built to define my homelab server using IaC, or [Infrastructure as Code](https://www.redhat.com/en/topics/automation/what-is-infrastructure-as-code-iac). This allows me to manage and provision my homelab server (and in the future, *servers*) through code and scripts, which has a few benefits. Mainly in my case:
1. A sort of backup that makes sure that even if my server were to burn down, I could buy a new one, and get it up and running exactly like the old one simply by performing a few manual steps in combination with the scripts in this project
2. A good way of documenting (and automating) all those small things you do to get something working the first time - changing permissions, editing configuration files, creating users, enabling system features etc - and then forget about since you never touch it again and forget to write down what you did
3. A robust and automated deployment pipeline for hosting my projects, so that I have a separate development environment where I will not affect the stability or uptime of the production environment, and once I want to release a new version an automated production deployment for easier and quicker updates

## Why is this public?
As I started developing more and more features, I started to get the idea of providing others with a simple way to set up their homelab with commonly used programs and features through IaC. I would like to share all the experience I gained and the time I put into this project with others, as I could never find something like this and had to go through all the articles, documentation and trial and error from scratch. That made me separate my own homelab from this project, so that my own homelab would be a replacable module used as configuration for the scripts. That would allow others to create their own homelabs with whatever they need to have by defining their own such module, while still using the same code to make it all happen. So I still use this repository for my homelab, but that configuration is hidden as it is my personal setup.

## How does it work?
In short, [Ansible](https://www.ansible.com/overview/how-ansible-works) is an open source tool for provisioning systems, deploying software, updating systems and much more. By creating Ansible scripts, called *Playbooks*, you can do all these things with an important difference from just creating scripts in `bash`, `Powershell` or alike: it is idempotent. Idempotence means that running the same script multiple times, yields the same result in the end. As an example, if one of your tasks is to add an SSH key to the `authorized_keys` file (append a string to a file), a normal script would add the same key again even if it has already been added (unless you specifically check for it). However, Ansible would only add that key if it is not already added, otherwise that task will be skipped. Since Ansible it built upon idempotency, you do not have to perform all these duplication checks and can rerun setup scripts without issues. This makes it perfect for something like this, as you rather define the end result you would like to accomplish instead of what changes to make as in a traditional shell script.

The Ansible playbooks read from the `Configuration/` folder where you put the configuration for your own Homelab, and uses that to configure the server, deploy your applications and so on. Playbooks can also import *roles*, similar to *functions* in programming, where you can define several tasks in a role such as deploying a docker container. Then you can import that role with different parameters to deploy several docker containers.

# Explaining the project
## The structure
The configuration for your homelab is stored in the gitignored `/Configuration` folder, which should have the same structure as the `/ConfigurationExample` folder. To version control your homelab IaC, initialize a repository inside the `/Configuration` folder, and then copy the contents of `/ConfigurationExample` into there. Then, it is time to customize your homelab. You can use the `/ConfigurationExample` structure and files to understand how to create your homelab through IaC, just be mindful that any files ending in `.vault` **should be encrypted using Ansible Vault**, and not be plain text files. In the example folder, they are plain text files so you can see the contents, but you should instead use `ansible-vault` to create such files as will be explained later.

On the remote homelab server: any repositories will be placed in the `/Repos` folder, while this repository will be placed inside the `/Homelab` folder. Any files used for deployment will be placed in the `/Deploy` folder. Although there are exceptions, in general DEV containers will use a bind mount to the repository for accessing the project files, so you can develop in live mode where changes will immediately affect the running container. In contrast, PROD containers will build once deployed, and store the files inside the container.

To keep everything organized, ports are placed in the `Configuration/group_vars/all/ports.yml` file. This allows you to keep all ports in one single file, allowing you to easily change them while looking for potential clashes. You can then reference those in your docker compose files with templating. To ensure you do not have any port clashes, you can run the `ansible-playbook setup/validate-port-clashes.yml` command to automatically check for port clashes, as long as it has the same type of structure as the example ports file.

## Static data and configs for containers
The `Containers` folder contains any data for your containers that you want version controlled. *Note:* you do not want any dynamic data in here as that will generate changes to your repository every time the container changes those files.

Files ending in `.j2` are Ansible templates, which are rendered when deploying. This lets them use the ports from `ports.yml` and the hosts from `hosts.yml`, so you never have to update a port in more than one place. As an example:
* `Containers/Homepage` contains the configuration for the [Homepage](https://gethomepage.dev) dashboard. Edit `services.yaml.j2` to change the links on your dashboard, and put any custom icons in the `icons` folder. Setting `server` and `container` on a service shows the status and health of that container, which Homepage reads through a read-only Docker socket proxy
* `Containers/Gatus` contains the configuration for [Gatus](https://github.com/TwiN/gatus), which checks your services every minute and shows their uptime history. To get alerts in Discord when something goes down, add a `vault_gatus_discord_webhook` with a Discord webhook URL to your `group_vars/homelab_docker/vault` file

## Docker container configuration
**Note: The deployment is based on Docker Compose V2.**

The `docker` folder contains all the configurations for your containers. Create a new folder inside here if you want a new container. Inside your container subfolder, you can put a `.env.prod.vault` or `.env.dev.vault` file as in the example, **HOWEVER** you should use encrypt these files so you do not have secrets in plain text, especially since you probably want to push your code to GitHub (even though in a private repository). As an example, for the `FullStackWebApp` example, you can run `ansible-vault create Configuration/docker/FullStackWebApp/Backend/.env.dev.vault` and enter your environment variables in that file. The files in the `ConfigurationExample` folder are *unencrypted for transparency*, but you should not reuse those files, instead use `ansible-vault` as explained to encrypt the files. But make sure you follow the name convention as seen in the `ConfigurationExample` folder, as the deployment scripts will look for files following that name convention.

Moving on to the actual containers, put your docker compose files inside that same folder, as seen in the `FullStackWebApp` example with the two compose files `fullstackwebapp-backend.dev.yml` and `fullstackwebapp-backend.prod.yml` for the two different environments.

Give your containers a `healthcheck` as in the examples, so Docker, Portainer and Homepage can show whether they are healthy and not only whether they are running. The healthcheck runs inside the container, so it can only use tools that exist in the image (for example `curl` in nginx images, `node` in Node.js images, or a TCP check with `bash` for databases).

If a container only uses a pulled image (it is not built), set `build: false` when deploying it with the `deploy-docker` role. The image is then pulled on every deployment, so you get the latest image for its tag.

## General instructions for configuration
You can customize your homelab by creating your own Ansible deployment scripts or docker composes, all in the `Configuration/` folder, where you will still have access to tools from the main repository such as the deployment roles in `/deploy/roles`. This will allow you to use this repository as a library for your own scripts, but also for instructions or examples. By having your own data inside the ignored `Configuration/` folder, you will still be able to pull the latest changes for new functionality or bug fixes, all while keeping your own Homelab IaC in your own private repository.

Many commands, files you have to create or instructions contain some data that needs to be replaced. An example might be the following line in a file:
```yml
favourite_fruit: YOUR_FRUIT_HERE
fruit_colour: 'YOUR_COLOUR_HERE'
```
As all homelabs differ, the values in my case might be *apple* and *green*, but in your case it could be *banana* and *yellow*. Always read the instructions carefully and be aware of special characters such as quotes. In your file, you would therefore put:
```yml
favourite_fruit: banana
fruit_colour: 'yellow'
```

Always read the instructions carefully as you often need to replace values with your own

# Setup
The first step is to clone this repository to your machine that you will use as your Ansible control node. As explained earlier, this can be any UNIX-like machine, or a Windows machine using WSL. 

For Windows users, you will be using WSL so continue reading to learn how to set it up.

For non-Windows users, you will also need an editor for configuring your repository. I strongly recommend VS Code, which for Windows users comes preinstalled through WSL, otherwise I would install VS Code before continuing with this guide.

**If you are not on Windows, skip the next section and instead continue reading [the following section](#setting-up-this-repository)**.

## For Windows users - Setting up WSL
Since Ansible does not have Windows support, the easiest solution is to set everything up in WSL (Windows Subsystem for Linux). WSL will act as your Ansible control node, which is the host from which you execute the scripts. Any mention of Ansible control node, will therefore refer to the WSL instance in this case.

1. Install WSL, either through command line or through the Windows Store. Note that virtualization needs to be enabled in the BIOS
2. Open the WSL terminal
3. Set up [Git Credential Manager](https://learn.microsoft.com/en-us/windows/wsl/tutorials/wsl-git#git-credential-manager-setup), the command depends on your Git version
4. Choose a root password for WSL by following [the WSL documentation](https://learn.microsoft.com/en-us/windows/wsl/setup/environment#set-up-your-linux-username-and-password)
5. Run `sudo nano /etc/wsl.conf`
6. Add the following:
```
[boot]
systemd=true
```
7. Restart WSL by closing any instances of WSL, and then running `wsl.exe --shutdown` in `cmd.exe`

The rest of the installation process will be carried out through the WSL terminal, and the development and usage of Ansible will be carried out through the VS Code instance opened in WSL.

## Setting up this repository
Run the following commands in the terminal:
1. `cd ~`
2. `mkdir Repos`
3. `cd Repos`
4. `git clone https://github.com/marc7s/Homelab.git`
4. `cd Homelab`
5. `chmod o-w .`

The last step is due to Ansible not liking config files in world writable folders (777 permissions).

Next, you can open the repository by running `code .` while still inside the `Repos/Homelab` folder.

### Installing Ansible prerequisites
In order for Ansible to work, we need to install some prerequisites. Run the following commands in the terminal:
1. Installing python:
  1. `sudo apt update && sudo apt upgrade`
  2. `sudo apt install python3 python3-pip ipython3`
2. Installing pipx:
  1. `python3 -m pip install --user pipx`
  2. `python3 -m pipx ensurepath`
3. Adding a preferred editor:
  1. `nano ~/.bashrc`
  2. Go to the bottom of the file and add this line: `export EDITOR=nano` to use nano
  3. Save the file
4. Restart your computer

### Creating your private homelab configuration repository
Next, you will need to create a new private repository to store your own homelab configuration. To do this, create an empty folder named `Configuration` at the root level of this repository, so that it is a sibling to the `ConfigurationExample` folder. Then, go inside that folder and initialize a new repository. To store your configuration privately on GitHub (which can act as a cloud backup of your homelab, excluding the ignored files), create a new private repository on GitHub and set that repository as the remote for the newly created repository inside the `Configuration` folder. Make sure that any files you place inside this private repository are directly inside the `Configuration` folder of this repository. For example, if you create a `README.md` file on the root level of your private repository, the relative path to that file should be `Homelab/Configuration/README.md`.

Next, copy **the contents** of the `ConfigurationExample` folder, *without copying the folder itself*, so that the `Configuration/` folder exactly matches the `ConfigurationExample` folder. You will modify your configuration at a later stage.

## Keyword clarification
To follow the instructions, you need to give your homelab server a name. In the instructions, I will refer to it as `homelabservername`. Any time you see this, you should replace it with the name of your homelab. I have not tested it, but names containing spaces should be fine but I would recommend against it. Instead I would use a lower case name without spaces or special characters.

In the same fashion, the "Configuration repository" refers to your private repository placed inside `Configuration/`, that contains your own homelab definition. If you name that repository `HomeLabConfiguration`, then "Configuration repository name" would be `HomeLabConfiguration`.

At the moment, it walks you through every step, but if your homelab looks different (for example you do not want TrueNAS, or Home Assistant) you have to be creative when reading and skip those specific steps.

Otherwise, I would urge you to follow the instructions exactly as they are, since there are scripts that depend on you having set everything up in a precise way, with certain folder structures with specific names and so on.

## Installing Proxmox
1. Install Proxmox VE 9, which the playbooks are written for (it is based on Debian 13 "trixie"). [Download](https://www.proxmox.com/en/downloads). Use a tool like [Rufus](https://rufus.ie/) to get the ISO to a USB.
2. Follow the installation wizard to set it up. Set the hostname (FQDN) to `homelabservername.local`. [Reference](https://www.youtube.com/watch?v=sZcOlW-DwrU)
3. Connect to Proxmox at `PROXMOX_IP_HERE:8006`, replacing with the IP the server got (check your router), log in with `root` and the password you set.

## Setting up a 10G NIC
If you have a separate Network Interface Card, such as a 10 Gbit network card that you would like your TrueNAS Scale instance to use for fast transfer speeds, follow the next steps. **If you do not have a separate NIC**, edit the `Configuration/group_vars/homelab_proxmox/vars.yml` and change the `network_bridge` values to `vmbr0`, which is the default network bridge. The Docker VM is on the same bridge as TrueNAS, so the NFS traffic between them stays inside the server instead of going through your network

If it is not a 10G NIC, you might have to modify the following instructions a bit to fit your situation.
1. In Proxmox, open the shell and run the following command: `dmesg | grep ixgbe`
2. That should show you the 10G NIC. Make a note of the MAC Address, you will need it in the next step
3. Follow the next steps [in the next section](#configuring-reliable-networking). Name the network device name "vmbr10" and make sure that matches with your `network_bridge` settings in the `Configuration/group_vars/homelab_proxmox/vars.yml` file

## Configuring reliable networking
Network interfaces might change if you reconfigure your server, as the names are generated, see [the documentation under the section Systemd Network Interface Names](https://pve.proxmox.com/wiki/Network_Configuration). To combat this, we set up links binding the MAC address of each NIC to a specific network interface name.

For each NIC, assign it a number 1-99. I will call this number NID. Then, under `/etc/systemd/network`, create a new file for each NIC named `NID-ethX.link`, where NID is the number you assigned and X is the identifier for the network device name. In the file, put the following:

```
[Match]
MACAddress=aa:bb:cc:dd:ee:ff

[Link]
Name=ethX
```
entering the MAC address of that NIC, and the corresponding network device name as the link name.

Then, update the network configuration to reference these interfaces, which is located under `/etc/network/interfaces`.

For example, if you have a built in 1Gbit port in the motherboard of the server with the MAC address `aa:aa:aa:aa:aa:aa` you wish to assign the name `eth1`, and a separate 10Gbit NIC with the MAC address `bb:bb:bb:bb:bb:bb` you with to assign the name `eth10`, you would run the following commands:

1. `nano /etc/systemd/network/1-eth1.link`
Content:
```
[Match]
MACAddress=aa:aa:aa:aa:aa:aa

[Link]
Name=eth1
```
2. `nano /etc/systemd/network/10-eth10.link`
Content:
```
[Match]
MACAddress=bb:bb:bb:bb:bb:bb

[Link]
Name=eth10
```
3. `nano /etc/network/interfaces`
Content:
```
...
iface eth1 inet manual
iface eth10 inet manual

auto vmbr0
iface vmbr0 inet static
        ...
        bridge-ports eth1
        ...

auto vmbr10
iface vmbr10 inet manual
  bridge-ports eth10
  bridge-stp off
  bridge-fd 0
```

## Preparing TrueNAS Scale
1. [Download](https://www.truenas.com/download-truenas-scale/) the TrueNAS Scale ISO that you want, and then go into `Configuration/group_vars/homelab_proxmox/vars.yml` and update the name of the ISO file for the TrueNAS Scale config, making sure it exactly matches the name of the ISO file (including the `.iso` file extension)
2. Upload the ISO to Proxmox through `Datacenter -> homelabservername -> local -> ISO Images -> Upload` and select the TrueNAS Scale ISO file

The Docker VM does not need an ISO, it is created from a Debian cloud image that is downloaded automatically. You can change which image is used with `cloud_image_url` and `cloud_image_checksum` in the same file.

## SSH keys
The playbooks connect to the servers with an SSH key, and the inventory does not contain any SSH passwords. If you use WSL, the key belongs to your Windows user (`C:\Users\YOUR_USER\.ssh\id_ed25519`), so the same key works both in Windows (for example in VS Code) and in WSL. Ansible uses a copy of it in `~/.ssh/id_ed25519` in WSL, since OpenSSH in WSL refuses keys on the Windows drive. Without WSL, the key is simply `~/.ssh/id_ed25519`.

The server setup playbooks start by running `setup/ssh-setup.yml`, which
* generates the key pair if it does not exist (for your Windows user if you use WSL), and keeps the copy in WSL up to date
* trusts the host key of each server the first time it connects, so you do not have to SSH into a server manually first, also in Windows. A host key that changes later (for example after reinstalling a server) is never replaced automatically, remove the old one with `ssh-keygen -R SERVER_IP_HERE` once you know why it changed
* authorizes the key for the SSH user and for `root` on each server, together with any keys in `ssh_keys_extra_public_keys`
* adds an entry for each server to the SSH config in both WSL and Windows, named after the server in `Configuration/hosts.yml` and logging in as `root` with the key. With `docker.local.com` in the inventory, you connect with `ssh docker.local.com`, or pick `docker.local.com` in the VS Code Remote SSH extension

As the key is not authorized on a new server yet, the first run has to log in with the password of the server instead. Run it once per server with `--ask-pass` (`-k`), and enter the SSH password when asked:
```
ansible-playbook setup/ssh-setup.yml --limit homelab_proxmox --ask-pass
```
After that, the key is used. The Docker VM does not need this, as cloud-init authorizes the key when the VM is created. You can run `setup/ssh-setup.yml` again at any time, or use `--tags ssh` on the server setup playbooks. If you replace the key of your Windows user, run it once more: it authorizes the new key while still connecting with the old copy, and only then updates the copy in WSL.

On the Docker VM, `root` can only log in with a key, never with a password, and any key that is not authorized by `setup/ssh-setup.yml` is removed (`ssh_keys_exclusive: true` in `Configuration/group_vars/homelab_docker/vars.yml`). This is not enabled for Proxmox, as the `authorized_keys` of its root user also contains the keys Proxmox uses itself.

## Installing Ansible
1. Install [Ansible](https://docs.ansible.com/ansible/latest/installation_guide/intro_installation.html#installing-ansible-on-specific-operating-systems)
2. Verify your installation by running `ansible --version`
3. Install the Ansible collections and roles used by the playbooks
`ansible-galaxy install -r requirements.yml`
4. Install the linters and the pre-commit hooks, see [Linting and pre-commit hooks](#linting-and-pre-commit-hooks)
5. Install sshpass
`sudo apt install sshpass`
6. Install pass
`sudo apt install pass`
7. Generate a GPG key for the password store and save it
`gpg --full-generate-key`
8. Initialize the password store with the `pub` string from the generated GPG key
`pass init [GPG pub]`
9. Add the ansible password
`pass insert ansible-vault-password`
10. Create a vault file
`ansible-vault create Configuration/group_vars/all/vault`
11. Add a password for that file if asked in a popup. This will be required later if the file needs to be viewed or changed
12. Enter the following content (with your own settings) inside that file and save it
```yml
---
vault_proxmox_ssh_username: YOUR_HOMELAB_SERVER_SSH_USERNAME_FOR_SUDO_COMMANDS_ON_THE_PROXMOX_SERVER
vault_proxmox_ssh_password: YOUR_HOMELAB_SERVER_SSH_PASSWORD_FOR_SUDO_COMMANDS_ON_THE_PROXMOX_SERVER

vault_proxmox_username: YOUR_HOMELAB_SERVER_USERNAME_FOR_LOGGING_IN_TO_PROXMOX
vault_proxmox_password: YOUR_HOMELAB_SERVER_PASSWORD_FOR_LOGGING_IN_TO_PROXMOX

vault_docker_ssh_username: YOUR_DOCKER_VM_SSH_USERNAME
vault_docker_ssh_password: YOUR_DOCKER_VM_SSH_PASSWORD

vault_docker_root_password: YOUR_DOCKER_VM_ROOT_PASSWORD

vault_github_username: YOUR_GITHUB_USERNAME
vault_github_pat: YOUR_GITHUB_PERSONAL_ACCESS_TOKEN # See the `Git access on the servers` section

local_repo_dir: THE_PATH_TO_THIS_REPO_IN_WSL
remote_repo_dir: THE_PATH_TO_THIS_REPO_ON_YOUR_REMOTE_SERVERS

control_node_root_password: THE_ROOT_PASSWORD_FOR_YOUR_ANSIBLE_CONTROL_NODE
```
13. Remove the placeholder `Configuration/group_vars/all/vault.example` file
14. You are now ready to run the playbooks using the `ansible-playbook` command. You will be instructed later when you should run playbooks. **If there are issues with the vault password file when trying to run the playbooks**, you could circumvent that by adding the parameter `--ask-vault-pass` to the end of the `ansible-playbook` command if you are having a hard time fixing the issue.

## Linting and pre-commit hooks
The repository is linted with [yamllint](https://github.com/adrienverge/yamllint) and [ansible-lint](https://github.com/ansible/ansible-lint), both locally through pre-commit hooks and on GitHub through the `Lint` workflow.
1. Install pre-commit
`pipx install pre-commit`
2. Enable the hooks for this repository by running `pre-commit install` in the root of this repository
3. Enable the hooks for your Configuration repository by running `pre-commit install` inside the `Configuration` folder

The hooks lint the files you commit, and refuse to commit any vault file (files named `vault` or ending in `.vault`) that is not encrypted with Ansible Vault, so you never push secrets in plain text by mistake. You can also run all hooks on every file with `pre-commit run --all-files`.

## Git access on the servers
The servers access your GitHub repositories over HTTPS with a token, so cloning, pulling and pushing never asks for credentials. The token is stored in `~/.git-credentials` (only readable by that user) for the SSH user and `root`, and git is configured to use it. The remote URLs of the repositories do not contain the token.
1. Create a [fine-grained personal access token](https://github.com/settings/personal-access-tokens/new) with access to your Configuration repository and every repository the servers clone, with the `Contents` permission set to `Read-only` (or `Read and write` if you want to push from the servers, for example when developing on the docker VM through VS Code)
2. Put it in `vault_github_pat` in `Configuration/group_vars/all/vault`, as shown above

It is set up by `setup/git-setup.yml`, which is part of the server setup playbooks. When the token expires, update it in the vault and run `ansible-playbook setup/git-setup.yml` (or `--tags git` on the server setup playbooks).

## Setting up the server
1. With a fresh proxmox installation, go into `Datacenter -> Resource Mappings` and add a mapping for the HBA if you have one with the name `HBA` under `PCI Devices`. Also add your Zigbee USB stick if you have one under USB Devices, with the name `Zigbee`. If you do not have an HBA, you need to comment out that line in the file `Configuration/group_vars/homelab_proxmox/vars.yml`
2. If you want to store the Docker VM on another disk mirror, create a ZFS-mirror through `Datacenter -> farm -> Disks -> ZFS -> Create: ZFS` with the name `dockerpool` and the RAID Level `Mirror`
3. Enter your homelab name in the file `Configuration/group_vars/homelab_proxmox/vars.yml`, by replacing the `api_host` and `node` values. Also check that the `local_storage_name` is set to match your setup. Set the `docker_storage_name` equal to `local_storage_name` if you want to store the Docker VM on the same pool, or choose another name if you want to place it there, for example `dockerpool` if you created that in the previous step. The `api_host` and `node` values are required because the deployment script needs to find the correct Proxmox instance, which is does by name
4. Run the proxmox pre-setup playbook
`ansible-playbook setup/pre-proxmox-setup.yml`
5. Go into the `Configuration/group_vars/homelab_proxmox/vars.yml` file and change the `enabled` attribute to `false` for the modules you do not want
6. Run the proxmox setup playbook
`ansible-playbook setup/proxmox-setup.yml`
7. Start the VMs, and enter them into the `Configuration/hosts.yml` file. Use the names your local DNS gives them (for example `docker.local.com`) if you have one, otherwise their IPs. The IP of the Docker VM is shown under `Summary` in Proxmox once it has booted. Everything else (the SSH config, Homepage and Gatus) uses the names from this file, so if a name changes you only change it there

### Backing up the VMs
The VMs are backed up every quarter (03:00 on the 1st of January, April, July and October), keeping the last 3 backups of each. The TrueNAS VM is backed up to the local storage of Proxmox, since backing it up to a share it serves itself would not help if it breaks. Only its boot disk is backed up, not the pools on the disks of the HBA. The other VMs are backed up to a share on TrueNAS. Snapshot mode is used, so the VMs keep running.
1. In TrueNAS, create a dataset for the backups and share it over NFS, allowing the IP of the Proxmox host
2. In Proxmox, go to `Datacenter -> Storage -> Add -> NFS`, with the ID `backups`, the TrueNAS IP as the server, the dataset as the export, and `VZDump backup file` as the content
3. In the Proxmox shell, create the backup jobs, changing the VM IDs if yours differ (the Home Assistant VM gets its ID from the helper script):
```bash
common=(--mode snapshot --compress zstd --zstd 4 --prune-backups keep-last=3 --notes-template "{{guestname}}" --enabled 1)
pvesh create /cluster/backup --id backup-truenas --schedule "*-1,4,7,10-1 03:00" --vmid 100 --storage local --comment "Quarterly: TrueNAS boot disk to the Proxmox SSDs" "${common[@]}"
pvesh create /cluster/backup --id backup-vms --schedule "*-1,4,7,10-1 03:15" --vmid 110,120 --storage backups --comment "Quarterly: docker and Home Assistant to TrueNAS" "${common[@]}"
```
The jobs are shown under `Datacenter -> Backup`, where you can also run them right away with `Run now`. Before a risky change, such as a major Proxmox upgrade, run them once by hand.

### Start order of the VMs
The order the VMs start in, and shut down in (reversed), is set with `vm_startup_order` in `Configuration/group_vars/homelab_proxmox/vars.yml`. It is applied by the proxmox setup playbook. Run it again after creating the Home Assistant VM
`ansible-playbook setup/vm-order.yml`

### Monitoring a UPS
With a UPS connected to the server over USB, [NUT](https://networkupstools.org/) can share its status with Home Assistant. Set `nut.enabled` to `true` in `Configuration/group_vars/homelab_proxmox/vars.yml` (the other settings are in `setup/roles/nut/defaults/main.yml`), then run
`ansible-playbook setup/nut-setup.yml`

In Home Assistant, add the `Network UPS Tools (NUT)` integration, with the IP of the Proxmox host, port `3493`, and no username or password. If Home Assistant is on another VLAN than Proxmox, first add a firewall rule in the router allowing it to reach TCP port 3493 on the Proxmox host. The server is not shut down automatically on power loss.

## Setting up the Docker VM
The Docker VM is installed by cloud-init on its first boot, with the `vault_docker_ssh_username` user, the `vault_docker_ssh_password` password and the `vault_docker_root_password` root password from the vault, the SSH key of the controller, and the QEMU guest agent (see `setup/templates/docker-vm-user-data.yml.j2`).
1. Create a vault file for the docker setup by running `ansible-vault create Configuration/group_vars/homelab_docker/vault` and enter the following (modifying the values according to your needs):
```yml
---
configuration_repository_name: YOUR_CONFIGURATION_REPOSITORY_NAME

docker_container_repositories:
  - Repository 1 name
  - Repository 2 name
  - ...

docker_static_website_repositories:
  - Repository 1 name
  - Repository 2 name
  - ...

docker_nfs_mounts:
  - { src: 'NAS_IP_HERE:/mnt/pool/dataset', path: '/mnt/local/mount/path', opts: 'rw' }
  - { src: 'NAS_IP_HERE:/mnt/pool/readonly-dataset', path: '/mnt/readonly/mount', opts: 'ro' }
```
The docker VM does not have `sudo`, so the playbooks use `su` to become root, as set by `ansible_become_method: su` in `Configuration/group_vars/homelab_docker/vars.yml`. The NFS mounts in `docker_nfs_mounts` are only set up if you set `docker_nfs_mounts_enabled: true` in that same file. The `src` of each mount is `NFS_SERVER_IP:/exported/path`, where the path must match the export on the NFS server exactly, and the docker VM must be allowed to access the share (in TrueNAS, its IP or subnet must be in the share's Networks/Hosts, or both must be empty).

Here, `docker_container_repositories` are all the repositories your docker containers will require, **except** static website repositories (they will be hosted with PHP, so they can either be static HTML or PHP projects). Those should be placed in `docker_static_website_repositories` instead. The docker setup script will clone all these repositories for you, that you may then reference in docker composes or playbooks
2. Remove the placeholder `Configuration/group_vars/homelab_docker/vault.example` file
3. Run the docker setup playbook, which sets up SSH and git access, installs Docker and clones the repositories
`ansible-playbook setup/docker-setup.yml`
4. Inside the project folders of the `Configuration/docker/` folder, create `.env.ENV_NAME_HERE.vault` files using `ansible-vault create Configuration/docker/PROJECT_NAME_HERE/.env.ENV_NAME_HERE.vault`, and enter the environment variables needed by the project in there. For example for the dev environment of the backend for the `FullStackWebApp` example, you would run `ansible-vault create Configuration/docker/FullStackWebApp/Backend/.env.dev.vault`
5. Deploy the infrastructure containers (Portainer, Homepage, Gatus and the Cloudflare tunnel)
`ansible-playbook Configuration/deploy/infra-deploy.yml --extra-vars env=prod`
6. Go to the Portainer instance at `https://DOCKER_VM_IP_HERE:9443` and create a password for the `admin` user. Portainer is deployed like any other container, so use it to look at your containers, but make changes in this repository
7. Run the different deployment scripts for the projects, following the syntax `ansible-playbook Configuration/deploy/STACK_NAME_HERE-deploy.yml --extra-vars env=ENV_NAME_HERE` where `ENV_NAME_HERE` is either `dev` or `prod`

### Showing Proxmox and TrueNAS on the dashboard
Homepage always shows whether Proxmox and TrueNAS respond (`siteMonitor`). It can also show the VMs and CPU and memory usage of Proxmox, and the load, uptime and alerts of TrueNAS, when you give it read-only access:
1. Create a read-only Proxmox API token with `ansible-playbook setup/dashboard-setup.yml` (also part of `setup/pre-proxmox-setup.yml`). Add the secret it shows to `Configuration/group_vars/homelab_docker/vault` as `vault_homepage_proxmox_token_secret`
2. In TrueNAS, create an API key (`Credentials -> Users`, preferably for a user with the `Read-only Administrator` role) and add it to the same vault as `vault_homepage_truenas_api_key`. Set `homepage_truenas_widget_version` in `Configuration/group_vars/homelab_docker/vars.yml` to `2` if you run TrueNAS 25.04 or later
3. Deploy the dashboard with `ansible-playbook Configuration/deploy/infra-deploy.yml --extra-vars env=prod --tags dashboard`

The widgets are left out until their secret is in the vault.

### Setting up Cloudflare DDNS
If you do not want to set up Cloudflare DDNS, you can skip this part.
1. Copy the file located in `ConfigurationExample/Containers/Cloudflare_DDNS/config.json`, so it is located at `/Homelab/Configuration/Containers/Cloudflare_DDNS/config.json` on the docker VM
2. Replace the api token with one you generate, through `Cloudflare Dashboard -> My Profile -> API Tokens -> Create Token -> Edit zone DNS template, choose the correct zone from the dropdown and save`

### Nightly maintenance of the public containers
The docker setup playbook installs a timer (the `docker_maintenance` role) that runs every night at 04:00 for the containers that are public through the Cloudflare tunnel, listed in `docker_maintenance_projects` in `Configuration/group_vars/homelab_docker/vars.yml`:
1. It applies patch updates: the compose files use minor version tags (such as `nginx:1.30-trixie`), so it pulls the images again and recreates the containers whose image changed. Those are down for a few seconds. Built images and images pinned to a full version are left alone
2. It scans the images with Trivy, and sends the HIGH and CRITICAL vulnerabilities that have a fix to the Discord webhook in `vault_gatus_discord_webhook`. These are the ones the patch updates could not fix, so they need a newer minor or major version (tested in DEV first), or a redeploy for the self-built images

Nothing is sent when everything is fine. Install or update it with `ansible-playbook setup/docker-setup.yml --tags docker-maintenance`, see what it would do with `python3 /usr/local/lib/docker-maintenance/docker-maintenance.py --dry-run` on the docker VM, and see the last runs with `journalctl -u docker-maintenance`.

### Connecting to a Database
Once Portainer is up and running, you should be able to connect to the SQL Server database. You can try that it works by SSHing into the portainer VM, then running `docker exec -it sqlserver "bash"` to start an interactive bash terminal inside the `sqlserver` docker container, then running `/opt/mssql-tools/bin/sqlcmd -S localhost -U SA`, entering the SA account password (from the `.env.dev.vault` file). It should then display `1>` if it is working, according to the [documentation](https://learn.microsoft.com/en-us/sql/linux/quickstart-install-connect-docker?view=sql-server-ver16&preserve-view=true&pivots=cs1-bash#connect-to-sql-server).

If that works, you should also be able to remote into the SQL server instance as long as you have network access to the server, for example by using a computer on the same network. Through SSMS, you can connect to the instance by selecting `Database Engine` as the server type, entering `tcp:IP_OF_PORTAINER_VM_HERE,1433`, substituting with the correct IP, choosing `SQL Server Authentication` with `SA` as the Login and the password from the `.env.dev.vault` file.

## Debugging Docker container deployments
If you are having issues when trying to set up a new docker container deployment, you can follow the below steps to hopefully gain more insight into the issue.
1. Go to the folder where the project with the Dockerfile is stored
2. Add a `RUN ls` to the Dockerfile where you would like to debug the files. To list files inside a folder, you can use the command `RUN ls folder_name`
3. Run `docker build --progress=plain --no-cache .` to build the container and see the output
4. You can also use the VS Code Docker extension to see the file system inside the containers etc

## Setting up Home Assistant
If you do not want a Home Assistant VM, you can skip this part.
### Creating the VM
The VM is created using *ttecks* helper script. You can find it on [his website](https://tteck.github.io/Proxmox/) under `Home Assistant -> Home Assistant OS VM`, but here is the command: 

```bash
bash -c "$(wget -qLO - https://github.com/tteck/Proxmox/raw/main/vm/haos-vm.sh)"
```

Run this in the Proxmox console, `Datacenter -> homelabservername -> Shell`.
I have allocated 32GB of disk space and 8GB of RAM to the VM, in the installer you have the possibility to customize your installation if you want.

### Adding Zigbee USB device
If you do not have a Zigbee USB stick, you can skip this part.
1. On the VM, under `Hardware`, select `Add -> USB Device -> Use mapped Device -> Zigbee`. I couldn't find a way to automate this through Ansible, as I was able to with the mapped PCI device

### Setting up Zigbee2MQTT
If you do not have a Zigbee USB stick or do not want to use Zigbee2MQTT, you can skip this part.
Reference: https://www.youtube.com/watch?v=4y_dDgo0i2g but with changes
1. `Settings -> Add-ons -> Add-on store -> Mosquitto broker -> Install`
2. Go to the Mosquitto broker add-on, under Info enable `Start on boot` and `Watchdog`. Finally, start the add-on
3. `Settings -> Devices & services -> mqtt popup -> Configure -> Submit -> Finish`
4. `Settings -> Add-ons -> Add-on store -> top right three dots -> Repositories` and enter `https://github.com/zigbee2mqtt/hassio-zigbee2mqtt` then Add and Close, then refresh browser
5. Select the `Zigbee2MQTT` add-on, install and enable `Watchdog`, `Show in sidebar` and `Start on boot`
6. Under Configuration, in the `serial` field, enter the following:
```
port: USB_PORT_HERE
adapter: ezsp
```
replacing with the path to the Zigbee USB stick, with you can find under `Settings -> System -> Hardware -> All hardware -> Search for USB, and expand the correct one, then you have it under ID`
IMPORTANT NOTE: The `adapter` part is only needed for some Zigbee sticks, for example the Sonoff ZBDongle-E (SONOFF-ZB-USB-E) needs to have it, but it should be omitted for other sticks, like the Sonoff USB ZigBee dongle (SONOFF-ZB-USB). Check the settings depending on which stick you have
7. Under `Info`, click Start
8. To add devices, press the button in the top to allow all connections, then put the device into pairing mode

### Setting up Tailscale for remote access
1. Add the Tailscale add-on and set it up
2. Use the Tailscale IP of the Home Assistant VM as the external URL, for example `http://100.100.100:8123`

### Setting up Node-RED
1. `Settings -> Add-ons -> Add-on store -> Node-RED -> Install`
2. Go to the Node-RED add-on, under Configuration enter a password and disable SSL, then select Save. Then, under Info, enable `Start on boot` and `Watchdog`. Finally, start the add-on


### Setting up Gmail notifications
1. Follow [this guide](https://www.home-assistant.io/integrations/google_mail/) to set up the Gmail integration
2. To test that it works, go to `Developer tools -> Services -> Select the service here, it should start with Notifications and contain your email address with underscores`
3. Enter a `message` and optionally a `title`. Under `target`, enter the email address you want to send an email to
4. Press `Call service` and check that the email went through

### Setting up low battery warnings
1. Import the blueprint from [here](https://community.home-assistant.io/t/low-battery-level-detection-notification-for-all-battery-sensors/258664)
2. Under `Actions`, choose `Call service` and select the email notification service. It should start with `Notifications:` and contain your email address with underscores
3. Edit the code in YAML and change it to this (but keep the service part, instead of this placeholder), and change the targets
```yaml
service: notify.your_email_with_underscores
data:
  title: "[HA] Low Battery"
  message: "<h1>Low battery warning!</h1><br><b>Sensors:</b><br>{{sensors}}"
  target:
    - first.target@email.com
    - second.target@email.com
```

### Setting up custom binary sensors
1. Install the `File editor` add-on
2. Enable `Start on boot`, `Watchdog`, `Auto update` and `Show in sidebar`
3. Start the add-on
4. Open the file editor, and in the `/config` folder, locate `configuration.yaml`
5. Add the following line to it:
```
binary_sensor: !include binary_sensor.yaml
```
6. Create a new file, name it `binary_sensor.yaml`
7. Add your custom sensors in that file, for example an on/off state depending on whether something is drawing power:
```yaml
- platform: template
  sensors:
    homelab_status:
      friendly_name: "Homelab Running"
      value_template: "{{ states('sensor.outlet_power_sensor_name')|float > 2.0 }}"
```

### Fixing Shelly device push update failure
Reference: https://www.home-assistant.io/integrations/shelly/#shelly-device-configuration-generation-1
1. If you are using a Wifi network with several access points, enable `Client AP Roaming` under `Internet & Security`
2. Under `Internet & Security`, under `ADVANCED - DEVELOPER SETTINGS`, enable `CoIoT` and in the `CoIoT peer` field, enter `HOME_ASSISTANT_IP_HERE:5683`, replacing with your home assistant IP but keeping the port
3. Restart the device, through `Settings -> DEVICE REBOOT`

## Setting up TrueNAS Scale
Configure your instance as you need and create the shares you need.
### Accessing TrueNAS Scale SMB shares from the Ansible controller
1. Create a vault file
`ansible-vault create Configuration/group_vars/controller/vault`
2. Add a password for that file if asked in a popup. This will be required later if the file needs to be viewed or changed
3. Enter the following content (with your own settings) inside that file and save it
```yml
---
controller_smb_mounts:
  - { src: '//TRUENAS_SCALE_IP_HERE/TRUENAS_SCALE_MOUNT_PATH_HERE', path: 'CONTROLLER_MOUNT_PATH_HERE', opts: 'vers=3', username: 'SMB_USERNAME_HERE', password: 'SMB_PASSWORD_HERE' }
```
The username and password are stored in a credentials file that only root can read, instead of in plain text in `/etc/fstab`.
4. Remove the placeholder `Configuration/group_vars/controller/vault.example` file
5. Run the controller setup with `ansible-playbook setup/controller-setup.yml`

## Setting up proxbox (a copy of the server for development and testing purposes)
This is useful for development of this project, as it allows you to virtualize a new homelab server, treating it as a new homelab. In that nested server running Proxmox, you can run the playbooks to validate that everything works, and easily wipe the VM to start over from scratch, making sure you have not forgotten to automate or document any required steps.

1. Check that your CPU supports nested virtualization
  For AMD CPUs, run
  `cat /sys/module/kvm_amd/parameters/nested`
  For Intel CPUs, run
  `cat /sys/module/kvm_intel/parameters/nested`.
  If the output is `Y` or `1`, nested virtualization is supported. If it is `N` or `0`, it is not.
  Check out [how to enable it](https://ostechnix.com/enable-nested-virtualization-in-proxmox/) if it is disabled.
  Since we will run Proxmox inside Proxmox, nested virtualization is required for creating the proxbox development environment

2. Create a new VM in Proxmox, setting `CPU type` to `host` and assigning it the Proxmox ISO
3. Start the VM, complete the Proxmox installation
4. Enable ssh access by running `nano .ssh/authorized_keys` and adding the same SSH key as you used for the main server (the contents of `~/.ssh/id_ed25519.pub` on the Ansible controller) on a new line
5. Connect to the proxbox instance by running `ssh root@PROXBOX_IP_HERE` and check that it works
6. Go into the Homelab Proxmox UI (not the proxbox UI) and stop the VM, right click it and select Convert to template
7. Rename the template to `proxbox-template`
8. Right click the template, select `Clone`, give it a name and start the cloned container
9. Edit the `Configuration/group_vars/homelab_proxmox/vars.yml` file, changing the settings as you wish. For the best setup, you should use the same configuration as for the homelab server itself, but you could decrease the resources such as RAM or disk space as this is only for testing. However, be careful with decreasing the disk space too much, you could run into issues where you run out of disk space, meaning you would have to recreate the VM to increase the disk space
10. Now you can run the Ansible scripts for setting up the server, as long as you change `ansible.cfg` to use the `dev-hosts.yml` inventory file instead of `hosts.yml`

## Deployment
Run the correct deployment scripts, depending on what you want to deploy. Adding tags means Ansible will skip any tasks without those specific tags, which allows you to deploy only a specific project.
An example could be
`ansible-playbook Configuration/deploy/infra-deploy.yml --tags homepage --extra-vars env=prod`
or, to deploy all `infra` projects to PROD,
`ansible-playbook Configuration/deploy/infra-deploy.yml --extra-vars env=prod`

Note that if using the `deploy-docker` or `deploy-static-web` roles to deploy, you can even use templating inside the docker compose files. In PROD, static websites are served from a copy of their repository in `/Deploy/Static-Websites/prod-PROJECT_NAME/www`, taken when deploying, with their PHP pages rendered to static files so no PHP runs in PROD (the PHP processor is only used in DEV). A website that is built elsewhere, for example on your own computer, can instead be served from the zip of the build with `prebuilt_archive`, and `prod_port` publishes a PROD website on a port of the docker VM, for websites that are only meant for your local network (see `deploy/roles/deploy-static-web/meta/argument_specs.yml` and the example in `ConfigurationExample/deploy/web-deploy.yml`). The rendered compose files are placed in `/Deploy/compose` on the docker VM, named `PROJECT_NAME-ENV_NAME.yml`.

### Deploying from a GUI
Instead of typing the commands, you can start a small web GUI from WSL:
```
python3 tools/deploy_gui.py
```
and open `http://localhost:8765` in your browser (also from Windows). It asks for your GPG passphrase once at startup, so the vault password is available to the deployments.

Choose one or more environments, the pipelines (the playbooks in `Configuration/deploy`), and per pipeline either all tags, only some tags (`--tags`), or all except some tags (`--skip-tags`). The GUI shows the `ansible-playbook` commands it will run before you start, and streams their output. It does not have any deployment logic of its own, and it reads everything from the files every time you open it:
* the pipelines are the playbooks in `Configuration/deploy`
* the tags are the tags in each playbook, listed with the tasks each of them runs. A task gets the tags of the blocks it is in as well, the same way Ansible applies them, so give a block only the tag of the whole project and the tasks in it their own tags
* the environments are the `env` choices of the `deploy-docker` role, and the environments of a tag come from the `when` conditions on `env` of its tasks. Commands that would not deploy anything (for example a PROD-only tag in DEV) are left out

It only listens on `127.0.0.1`, and only accepts requests from its own page.

### Checking for drift
To check that the containers on the docker VM match this repository, run
`ansible-playbook deploy/drift-check.yml`

It does not change anything, but reports containers that were created outside of these playbooks (for example with `docker run` or as a stack in Portainer), PROD containers that are missing or not running, and unhealthy containers. It fails if it finds anything, add `--extra-vars drift_check_fail=false` to only report.

## Creating database backups
### Creating a backup
1. Connect to the database through SSMS, then right click the database and select `Tasks -> Back Up...`
2. As the source, select the correct database, and for `Backup type` select Full
3. Under destination, for `Back up to:`, select `Disk`, and then enter `/var/opt/mssql/data/backup.bak`
4. Open a new WSL instance, and enter `scp root@DOCKER_IP_HERE:/Deploy/DATABASE_PROJECT_PATH_HERE/data/backup.bak ./Database-DATE_HERE.bak`
5. Execute `explorer.exe .` to open an Explorer window in that folder, taking you directly to the backup file which you can then move to where you would like to store it

### Restoring from backup
1. Open a new WSL instance, cd to the location of the backup `.bak` file, and enter `scp ./BACKUP_FILE_NAME.bak root@DOCKER_IP_HERE:/Deploy/DATABASE_PROJECT_PATH_HERE/data/DatabaseBackup/backup.bak`
2. Connect to the database through SSMS, then right click the Databases folder and select `Restore Database...`
3. Choose `Device` as the source, press the three dots to select the media, then press `Add` and navigate to `/var/opt/mssql/data/DatabaseBackup` and choose the `backup.bak` file

# Thanks
Special thanks to [Jeff Geerling](https://github.com/geerlingguy) for the Ansible roles that were really helpful to this project.