# Smart Student At-Risk Prediction System

A Flask and Scikit-learn application for multi-class academic performance prediction.

## Features

- Login-protected dashboard
- Sign-in and create-new-user options
- Add and remove student names from Student Records
- Modern responsive dashboard with six linked experiences
- Student prediction form with server-side validation
- Decision Tree, Random Forest and KNN model comparison
- Accuracy, precision, recall, F1-score and confusion-matrix metrics
- Chart.js analytics and searchable student records
- SQLite prediction history (works without external database setup)
- Optional MySQL schema in `database/schema.sql`
- Downloadable visual PDF prediction report with student indicators, confidence and recommended actions (PDF charts are static)
- Fully self-contained local deployment with no CDN or internet requirement

## Offline deployment

The simplest one-click option is to double-click `open_student_app.bat` or the
**Open Smart Student App** shortcut on the desktop. It starts the local server,
starts the public tunnel, and opens the website in the default browser.

The stable fixed on-this-PC shortcut is `open_website.url`, which opens
the `studentapp://open` protocol. It starts the app and tunnel even if neither
is running, then opens the current public link or local login page. Quick-tunnel
public URLs change after tunnel restarts; a permanent public domain requires a
named tunnel or hosted deployment.

The complete website runs locally on Windows with Python and its installed dependencies. Chart.js and all application assets are stored inside the project; no external CDN or internet connection is required. The server uses HTTPS with a local certificate authority.

1. Start the server once so it creates `certs\lan-ca.crt` and the server certificate.
2. On the server computer, run `trust_local_certificate.bat` once to trust the local authority in the current Windows user account.
3. On each other device, copy only `certs\lan-ca.crt` from the server and install it as a trusted root certificate. On Windows, use the certificate import wizard and select **Current User** > **Trusted Root Certification Authorities**. Other operating systems require their own certificate trust steps.
4. Open `https://<server-LAN-IP>:5000`. For the current Wi-Fi network, the address is `https://10.201.16.95:5000`.

Never copy or share the `.key` files. The certificate must be trusted on each device or its browser will continue to show a security warning. The LAN IP can change when connecting to another network; check the server computer's Wi-Fi IPv4 address and use that address in the link.

## Important data note

`data/student_data.csv` is **synthetic demonstration data** with category labels. It is suitable for showing the complete system and project workflow, but it is not clinical or institutionally validated evidence. For a real deployment, use a properly labelled, governed, institution-approved dataset and document data collection and bias controls.

## Installation

For Windows, double-click `start_website.bat` to start the Flask server and open the website directly in Google Chrome.

To keep the website running after closing VS Code:

1. Double-click `install_persistent_startup.bat`.
2. The server and public tunnel start in the background and restart after Windows sign-in.
3. Share the current public URL in `public_link.txt`. Quick-tunnel URLs can change when the tunnel restarts.

The computer must remain on and connected to the internet for the public link to work. A stable link that works when this computer is off requires a cloud host or a named tunnel and domain.

Use `stop_website.bat` to stop the background server and public tunnel.

## Permanent Render deployment

The included `render.yaml` config deploys the app with HTTPS and a permanent
`*.onrender.com` URL:

1. Create a GitHub repository and push the project. Do not upload `.key` files,
   `cards.cookies`, `cloudflared.exe`, or `student_predictions.db`.
2. Open Render and choose **New > Blueprint**.
3. Connect the GitHub repository.
4. Render deploys using `render.yaml`.
5. Copy the Render URL and open `/login`, for example:
   `https://your-app.onrender.com/login`.

Use the WhatsApp button in the app header to share the permanent URL.
The SQLite database is ephemeral on Render's free plan unless a persistent disk
is added and `DB_PATH` is configured. For production data, use a persistent
database service.

1. Install Python 3.10 or newer.
2. Open a terminal in this project folder.
3. Create and activate a virtual environment:
   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
4. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
5. Train and compare the models:
   ```powershell
   python train_models.py
   ```
6. Start Flask:
   ```powershell
   python app.py
   ```
7. Open `https://127.0.0.1:5000` (trust the local certificate first to avoid a browser warning).

## Model workflow

The training script loads the CSV, removes identifier columns, imputes missing values, encodes any categorical columns, scales numeric features and compares:

- Decision Tree
- Random Forest
- KNN

The model with the highest weighted F1-score is saved to `models/student_model.joblib`. Flask loads this model for prediction requests.

## Optional MySQL

The application uses SQLite by default. The supplied MySQL schema is an alternative for institutions that configure MySQL. The model workflow does not require MySQL.
