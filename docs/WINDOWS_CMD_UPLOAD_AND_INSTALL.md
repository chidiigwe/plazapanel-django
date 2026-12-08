# Windows Command Prompt Upload and Install

```cmd
cd %USERPROFILE%\Downloads
scp plazapanel_phase37_website_provisioning_finalization.zip root@104.225.219.37:/root/
ssh root@104.225.219.37
```

On the host:

```bash
lxc file push /root/plazapanel_phase37_website_provisioning_finalization.zip plazapanel/root/
lxc exec plazapanel -- bash
```

Inside the container:

```bash
apt update
apt install -y unzip

cd /root
rm -rf /root/plazapanel_phase37_website_provisioning_finalization
unzip -o plazapanel_phase37_website_provisioning_finalization.zip

cd /opt/plazapanel/plazapanel_phase1
cp -r /root/plazapanel_phase37_website_provisioning_finalization/* .

bash apply_phase37.sh
```
