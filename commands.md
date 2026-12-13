deployed in hetzner
username - Pradpteltd@gmail.com
passowrd - Destiny@001*

UI managerd in Godaddy and Vercel for Rhinofoster.

ssh root@159.69.200.16

# 1. Get the latest code (skip the clone if you already did it)
git clone https://github.com/prahasithreddy/Granite-Prad-2.0.git
cd Granite-Prad-2.0
# if it's a private repo, use your GitHub username and a personal access token as the password

# 2. Optional safety backup of the database
cd /opt/granite && docker compose exec backup ls -la /app/backups; cd -

# 3. Deploy
chmod +x deploy.sh
./deploy.sh