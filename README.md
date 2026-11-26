# NutriScan: deployment and maintenance guide

    Android app (WebView)  --HTTPS-->  Caddy  -->  FastAPI app  -->  PostgreSQL
    Web browser            --HTTPS-->                 |-- /data: photos, models, foods.csv

## 1. Run on your computer
    pip install -r requirements.txt
    uvicorn main:app --reload          # http://127.0.0.1:8000 ; uses SQLite in ./data

## 2. Deploy
You need a Linux server with Docker, a public IP, ports 80 and 443 open, and a domain
(for example a subdomain from the university IT cell) whose DNS A record points to the server.
Suggested starting size: 2 vCPU / 4 GB RAM / 40 GB disk (more for photo recognition or many photos).
Use the university data centre or a cloud region in India.

    # copy this folder to /opt/nutriscan, then
    cp .env.example .env          # fill DOMAIN, DB_PASSWORD, ADMIN_TOKEN
    docker compose up -d --build
    curl https://YOUR_DOMAIN/api/health

HTTPS certificates are obtained automatically by Caddy.
Update the code later: `./backup.sh && docker compose up -d --build`

Backups: `crontab -e` and add `30 2 * * * /opt/nutriscan/backup.sh`. Copy `backups/` to another machine and
practise a restore:

    docker compose stop app
    docker compose exec -T db pg_restore -U nutriscan -d nutriscan --clean --if-exists < backups/db-DATE.dump
    docker compose start app
    docker compose exec -T app tar -C /data -xzf - < backups/data-DATE.tar.gz

After restoring an old backup, delete again any accounts whose owners had asked for deletion since that date.

## 3. Android app
Option A, no software to install: push this folder to a **private** GitHub repository (the folder is the
repository root), open Actions > "Android APK" > Run workflow, enter your https address, download the APK.
This debug APK is for testing; each build is signed with a temporary key, so uninstall the old one first.

Option B: open `android/` in a current Android Studio, set `APP_URL` in `android/gradle.properties`, Run.
Release for Play Store: Build > Generate Signed App Bundle. Keep the keystore and its passwords safe.

The app loads your server, so web and server changes reach users without a new APK.
It needs an internet connection.

### Play Store checklist (check the current Play Console rules)
- Organization developer account (required for health apps); verify the package name `in.ac.drysrhu.nutriscan`
  belongs to your institution before the first upload.
- Target API level 36 (already set).
- Health apps declaration, Data safety form, content rating.
- Privacy policy URL `https://YOUR_DOMAIN/privacy` (finish the highlighted items first).
- Account deletion URL `https://YOUR_DOMAIN/delete-account` (put a support email in that page).
- "Not medical advice" disclaimer in the store description.
- Provide a reviewer login. A thin website wrapper can be questioned under Play's minimum-functionality rules.

## 4. What is saved
Accounts (hashed passwords), profile, weight history, meals, workouts, and meal photos **only with opt-in**.
Users can export and delete their data in the app. Turning photo sharing off deletes stored photos.
Forgotten password: `docker compose exec app python admin.py reset-password NAME` (verify identity first).

## 5. Updating the food table (no restart)
CSV columns, per 100 g: name,kcal,protein,carb,fat,fiber,iron,calcium,serving_g,diet(veg|egg|nonveg),meals(b/l/s/d letters, blank = not planned),is_fruit(0/1).
`ifct_convert.py` converts an IFCT table (edit its column names). Each upload replaces the previous CSV
(a .bak copy is kept) and is merged over the built-in foods. Rows with an existing name override it, so keep
`meals` and `serving_g` filled for those. Allergy matching covers common names only: review new dishes.

    curl -H "X-Admin-Token: $ADMIN_TOKEN" -F file=@foods.csv https://YOUR_DOMAIN/api/admin/foods

Diet rules, condition lists and targets are in `main.py`; have a dietitian approve changes, then redeploy.

### USDA reference data (FNDDS)
`reference/fndds.json.gz` (built from FNDDS 2021-2023) adds a searchable library, household portions, and sodium,
potassium, phosphorus, sugars, saturated fat, cholesterol, vitamin C, folate and B12.
- Built-in foods keep their original main values. Matched ones (`reference.MATCHES`) gain the extra nutrients.
- Matches marked "recipe" are US recipes: treat as estimates. Unmatched dishes show no extra values.
- Library foods can be logged but never enter meal plans. Their allergy and condition warnings are keyword based
  and **can miss ingredients**.
- Review: `python compare_foods.py` writes `food_comparison.csv`.
- New USDA release: `pip install openpyxl`, then
  `python build_reference.py NUTRIENTS.xlsx FOODS.xlsx PORTIONS.xlsx --release 2023-2025`, test, redeploy.
- Credit: U.S. Department of Agriculture, Agricultural Research Service. FoodData Central, https://fdc.nal.usda.gov/ (public domain, CC0 1.0).

### FAOSTAT state comparison
`reference/india_diet.json` holds India's 2011-12 household survey (national and state averages) from FAOSTAT
"Household Consumption and Expenditure Surveys: Food and Diet". It is shown for context only and changes no
targets, plans or warnings. Telangana uses the Andhra Pradesh figure. When FAOSTAT publishes a newer India survey:
`python build_state_diet.py DOWNLOADED.zip`, test, redeploy (update the expected values in the test).
Credit (CC BY 4.0): FAO. FAOSTAT: Household Consumption and Expenditure Surveys, Food and Diet. https://www.fao.org/faostat/

### FAOSTAT national context
`reference/india_context.json` holds India's food supply (first and latest year) and three health indicators, for
education only. Refresh when FAO updates the files:
`python build_india_context.py SUA_FOOD_AND_DIET.zip FOOD_SECURITY.zip`, update the expected test values, redeploy.
Credit (CC BY 4.0): FAO. FAOSTAT: Supply Utilization Accounts (Food and Diet); Food Security Data. https://www.fao.org/faostat/

### Food variety check (MDD-W)
Women aged 18-49 who are not pregnant see how many of FAO's 10 food groups they logged (goal: 5 or more, 15 g per group).
The dish-to-group list in `diversity.py` is approximate; a dietitian should review it (including peanuts, counted as nuts).
Foods added by `foods.csv` and many library foods are not classified. See
https://www.fao.org/nutrition/assessment/tools/minimum-dietary-diversity-women/en

The healthy-diet cost shown under "India today" comes from FAOSTAT "Cost and Affordability of a Healthy Diet".
`build_india_context.py` now takes that zip as its third file.

## 6. Updating the photo model
Set `INSTALL_ML=true` in `.env` and rebuild (first recognition downloads the base model; check its licence).
The base Food-101 model has few Indian dishes, so train your own:

1. Collect: opted-in users' photos are labelled when they confirm the food. Add a curated dataset too:
   `dataset/<food name exactly as in the app>/*.jpg`, ideally 100+ varied images per dish.
2. Export and **review by eye** (remove wrong labels, faces, documents):

       docker compose exec app python admin.py export-training /data/export-2027-01

3. Train, preferably on a separate GPU machine with `pip install -r requirements.txt -r requirements-ml.txt`:

       python train.py --data dataset --data export-2027-01 --unfreeze

   If DATABASE_URL is unset there, this works without the server. The result is in `data/models/food-…`.
4. Copy that folder to the server, add its entry from `registry.json`'s "versions" to the server's
   `/data/models/registry.json`, then activate. If you train inside the server container, step 4 is not needed.

       curl -X POST -H "X-Admin-Token: $ADMIN_TOKEN" https://YOUR_DOMAIN/api/admin/model/VERSION
       curl -X POST -H "X-Admin-Token: $ADMIN_TOKEN" https://YOUR_DOMAIN/api/admin/rollback

   Switching takes effect on the next photo, without a restart. The server copy must be readable by uid 10001.
Retrain monthly or once a few hundred new reviewed photos exist. Delete old exports: they may include photos
of users who have since withdrawn. Decide and publish how trained models treat withdrawn photos.

## 7. Before real users
- [ ] Qualified dietitian/doctor validates targets, GUIDE lists and pregnancy/kidney handling
      (pregnancy only prevents a calorie deficit; ICMR increments are not calculated).
- [ ] Replace approximate food values with licensed IFCT data.
- [ ] Privacy notice completed and reviewed (India's DPDP Act; main obligations apply from May 2027).
- [ ] Ethics approval if data is used for research.
- [ ] Restrict server access, apply OS updates, monitor disk space and `/api/health`.

## Tests
`tests/test_api.py` runs against a live **test** server: `BASE=… ADMIN_TOKEN=… python tests/test_api.py` (needs requests, pillow).

## Not included yet
Smartwatch sync (Health Connect), offline use, email password reset, self-service password change,
web admin screen, multiple server instances. Data in an old `db.json` is not migrated.
