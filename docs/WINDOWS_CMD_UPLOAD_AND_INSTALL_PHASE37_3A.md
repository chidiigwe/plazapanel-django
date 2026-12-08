# Windows CMD upload and install

From Windows Command Prompt:

```cmd
cd %USERPROFILE%\Downloads
scp plazapanel_phase37_3a_django_deployment_plan.zip root@104.225.219.37:/root/
ssh root@104.225.219.37
```

On the host:

```bash
lxc file push /root/plazapanel_phase37_3a_django_deployment_plan.zip plazapanel/root/
lxc exec plazapanel -- bash
```

Inside the container:

```bash
apt update
apt install -y unzip
cd /root
rm -rf /root/plazapanel_phase37_3a_django_deployment_plan
unzip -o plazapanel_phase37_3a_django_deployment_plan.zip
cd /opt/plazapanel/plazapanel_phase1
source env/bin/activate
bash /root/plazapanel_phase37_3a_django_deployment_plan/apply_phase37_3a.sh
```
