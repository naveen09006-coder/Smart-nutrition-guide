# Free deployment: Oracle Cloud + free domain + GitHub

For: no server, no domain, public launch (about 1000 users), builds on GitHub.
These steps have not been run end to end. Console labels may differ slightly.

## 0. Decide first
- Account owner: use a university-controlled e-mail, not a personal one.
- Domain: ask the university IT cell for e.g. `nutriscan.drysrhu.ap.gov.in`. The address is built
  into the Android app, so a later change needs a new app version. Keep the old address working
  until users have updated.
- App ID `in.ac.drysrhu.nutriscan`: confirm or change it before the first Play Store upload.

## 1. GitHub
Create a **private** repository whose top level is this folder (`.github` must be at the top).
With Git installed, inside the folder:

    git init -b main
    git add .
    git commit -m "NutriScan"
    git remote add origin https://github.com/YOUR-ACCOUNT/nutriscan.git
    git push -u origin main

Check that no `.env`, `.jks` or `.keystore` file was uploaded.

## 2. Oracle Cloud server
1. Sign up at https://www.oracle.com/cloud/free/ (expect a payment card check).
   Home region: India (Hyderabad or Mumbai). It cannot be chosen again for free resources.
2. Recommended: upgrade to Pay As You Go, so an idle server is not reclaimed. Create a budget
   alert at a very small amount, and create only Always Free-eligible resources.
3. Create instance: Ubuntu 24.04, shape VM.Standard.A1.Flex, 2 OCPU, 12 GB, boot volume 50-100 GB,
   public subnet. Download the SSH private key. On "out of host capacity", try another
   availability domain or try later.
4. Give the instance a **reserved** public IP.
5. In the subnet's security list add ingress rules: source 0.0.0.0/0, TCP, ports 80 and 443.
   Keep port 22 restricted to your own address if it is fixed.

## 3. Free domain (until the university gives one)
At https://www.duckdns.org sign in, create a name (for example `nutriscan-yourname`) and set its
IP to the reserved IP. Your address is `nutriscan-yourname.duckdns.org`.

## 4. Install and start
From your computer: `ssh -i your-key.key ubuntu@YOUR_IP`. Then on the server:

    sudo apt update && sudo apt -y upgrade
    curl -fsSL https://get.docker.com | sudo sh
    sudo usermod -aG docker ubuntu && exit        # then log in again

    sudo iptables -I INPUT 1 -p tcp --dport 80 -j ACCEPT
    sudo iptables -I INPUT 1 -p tcp --dport 443 -j ACCEPT
    sudo netfilter-persistent save

    ssh-keygen -t ed25519 -f ~/.ssh/id_ed25519 -N ""
    cat ~/.ssh/id_ed25519.pub     # GitHub repo > Settings > Deploy keys > Add (read only)
    git clone git@github.com:YOUR-ACCOUNT/nutriscan.git
    cd nutriscan
    cp .env.example .env && chmod 600 .env
    openssl rand -hex 24          # DB_PASSWORD
    openssl rand -hex 32          # ADMIN_TOKEN
    nano .env                     # set DOMAIN (no https://), DB_PASSWORD, ADMIN_TOKEN
    docker compose up -d --build
    docker compose ps
    docker compose logs --tail=50 app web

Open `https://YOUR-DOMAIN/api/health`. Then register a test account and try the app.
Leave `INSTALL_ML=false` for the first run. Photo recognition on this ARM server is untested.

For a launch event on shared Wi-Fi, raise `REGISTER_LIMIT` in `.env` (for example 500), run
`docker compose up -d`, and lower it afterwards.

Photo recognition: set `GEMINI_API_KEY` in `.env` (README section 6), then `docker compose up -d`.

## 5. Backups (do before real users)
    chmod +x backup.sh && ./backup.sh && ls -l backups
    crontab -e
    30 2 * * * /home/ubuntu/nutriscan/backup.sh >> /home/ubuntu/backup.log 2>&1

(Server time is normally UTC: 02:30 UTC is 08:00 IST.)
Copy backups off Oracle regularly, from a secured university computer:

    scp -i your-key.key -r ubuntu@YOUR_IP:nutriscan/backups ./nutriscan-backups

The files contain personal health data. Test a restore once (README, backups section).

## 6. Android app
Test build: GitHub > Actions > **Android APK** > Run workflow > `https://YOUR-DOMAIN`.

Release signing key: create once on your computer (needs a JDK), never inside the repository:

    keytool -genkeypair -v -keystore release.jks -alias nutriscan -keyalg RSA -keysize 4096 -validity 10000
    base64 -w0 release.jks > release.b64          # Linux
    base64 -i release.jks -o release.b64          # macOS
    certutil -encodehex -f release.jks release.b64 0x40000001   # Windows

GitHub repo > Settings > Secrets and variables > Actions, add:
`KEYSTORE_BASE64` (contents of release.b64), `KEYSTORE_PASSWORD`, `KEY_ALIAS` (nutriscan),
`KEY_PASSWORD`. Delete release.b64. Keep release.jks and its passwords in two safe places.

Release build: Actions > **Android release** > Run workflow > address and version code (1, then 2, ...).
The download contains the `.apk` (direct install) and the `.aab` (Play Store upload).

## 7. Updating the server
    cd ~/nutriscan && ./backup.sh && git pull && docker compose up -d --build

## 8. Before public launch
- Fill the placeholders in `static/privacy.html` and `static/delete-account.html`.
- Dietitian review of food values and advice.
- Test on several phones, and test with many simultaneous users (not yet load tested).
- Add an uptime monitor on `/api/health`.
- Google Play: organisation developer account for health apps; give the `/privacy` and
  `/delete-account` addresses.
