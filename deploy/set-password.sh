#!/bin/sh
# Sets ONE password for every staff dashboard login (municipal) and police login.
# Run on the VM:  sh ~/mycityai/deploy/set-password.sh
# The password is typed here (not shown on screen) and only written to deploy/.env and
# deploy/police.env on this server.
set -e
cd "$HOME/mycityai"

printf "New password for all dashboard logins: "
stty -echo
read -r P
stty echo
printf "\nType it again: "
stty -echo
read -r P2
stty echo
echo
[ "$P" = "$P2" ] || { echo "The two passwords do not match. Nothing changed."; exit 1; }
[ ${#P} -ge 8 ] || { echo "Use at least 8 characters. Nothing changed."; exit 1; }
case "$P" in
  *"|"* | *"&"* | *"\\"* | *" "*) echo "Please avoid | & \\ and spaces. Nothing changed."; exit 1 ;;
esac

sed -i "s|^SEED_STAFF_PASSWORD=.*|SEED_STAFF_PASSWORD=$P|" deploy/.env
sed -i "s|^SEED_PASSWORD=.*|SEED_PASSWORD=$P|" deploy/police.env

DC="sudo docker compose -f deploy/docker-compose.prod.yml --env-file deploy/.env"
echo "Restarting the backends with the new password..."
$DC up -d backend police >/dev/null 2>&1
sleep 25
$DC exec -T backend python -m app.seed --reset-staff-passwords | tail -1
$DC exec -T police python -m app.seed --reset-passwords | tail -1
echo "Done. Municipal staff and police accounts now use the new password."
echo "Note: ~/SETUP-INFO.txt still lists the old password."
