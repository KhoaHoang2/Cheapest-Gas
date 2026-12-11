# Gas Price Optimizer

A serverless, mobile-triggered Python + GitHub Actions tool that finds the cheapest gas stations near your location via **Scrappa's GasBuddy API**, ranks them by **True Net Cost**, and emails you a mobile-friendly HTML report with **1-tap Google Maps navigation links** over Gmail SMTP.

Trigger it from the **GitHub Mobile** app or directly from your iPhone home screen using **iOS Shortcuts**.

---

## How Ranking Works (True Net Cost)

Rather than sorting solely by pump price, **Gas Price Optimizer** accounts for the fuel burned driving out of your way and any brand loyalty or credit card rewards:

$$\text{Net Cost} = (G \times P) + \left(\frac{2d}{\text{MPG}} \times P\right) - \text{Rewards}$$

Where:
- $G$ = Fill-up volume in gallons (default: `12.0` in `config.py`)
- $P$ = Station price per gallon (`$`)
- $d$ = One-way distance to the station in miles (`2d` = round-trip detour)
- $\text{MPG}$ = Vehicle fuel economy (default: `28.0` in `config.py`)
- $\text{Rewards}$ = Brand-specific loyalty/cashback savings (`BRAND_REWARDS` in `config.py`), or fallback card cashback (`DEFAULT_CARD_CASHBACK_PCT`, default `2%`)

---

## Project Structure

```text
gas-price-optimizer/
├── config.py                   # Vehicle defaults, fuel IDs, and brand reward rules
├── gas_finder.py               # Scrappa API client, net cost ranker, HTML email sender
├── requirements.txt            # Python dependencies
├── test_gas_finder.py          # Unit tests (mocked API, no live calls)
├── .gitignore
├── README.md
└── .github/
    └── workflows/
        └── find_gas.yml        # Manual / API-triggered GitHub Actions workflow
```

---

## Setup Instructions

### 1. Configure Vehicle & Rewards (Optional)
Edit `config.py` to match your vehicle (`DEFAULT_GALLONS`, `DEFAULT_MPG`) and credit card / station loyalty rules (`BRAND_REWARDS`, `DEFAULT_CARD_CASHBACK_PCT`).

### 2. Add GitHub Repository Secrets
In your GitHub repository, go to **Settings → Secrets and variables → Actions → New repository secret** and add:

| Secret Name | Description |
| :--- | :--- |
| `SCRAPPA_API_KEY` | Your API key from [Scrappa](https://scrappa.co/) for the GasBuddy endpoint |
| `GMAIL_ADDRESS` | Gmail address used to send (and by default receive) the report |
| `GMAIL_APP_PASSWORD` | A 16-character [Google App Password](https://myaccount.google.com/apppasswords) (requires 2-Step Verification enabled on your Google account; do **not** use your regular Gmail password) |

*(Optional)*: Set `RECIPIENT_EMAIL` if you want reports sent to a different inbox than `GMAIL_ADDRESS`.

### 3. Create a GitHub Personal Access Token (PAT) for iOS Shortcuts
1. Go to GitHub **Settings → Developer settings → Personal access tokens → Fine-grained tokens** (or Classic tokens).
2. Grant **Actions: Read and write** (and **Contents: Read**) for this repository.
3. Copy the token — you will paste it into the `Authorization` header of your iOS Shortcuts.

---

## iOS Shortcuts Setup

Both shortcuts call GitHub's [`workflow_dispatch` REST API](https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event):

- **URL:** `https://api.github.com/repos/<OWNER>/<REPO>/actions/workflows/find_gas.yml/dispatches`
- **Method:** `POST`
- **Headers:**
  - `Accept`: `application/vnd.github+json`
  - `Authorization`: `Bearer <YOUR_GITHUB_PAT>`
  - `X-GitHub-Api-Version`: `2022-11-28`

### Shortcut 1: "Find Gas" (1-Tap Default: `regular` + Live GPS)

Ideal for your iPhone Home Screen or Action Button—runs immediately with zero prompts.

1. Open the **Shortcuts** app on iOS and tap **+** to create a new shortcut named **`Find Gas`**.
2. Add action **Get Current Location** (set Precision to *Hundred Meters* or *Best* for speed).
3. Add action **Text** with content:
   `[Current Location (Latitude)],[Current Location (Longitude)]`
   *(Tap the Latitude and Longitude properties inside the Current Location variable).*
4. Add action **Get Contents of URL**:
   - **URL:** `https://api.github.com/repos/<OWNER>/<REPO>/actions/workflows/find_gas.yml/dispatches`
   - **Method:** `POST`
   - **Headers:** `Accept`, `Authorization`, and `X-GitHub-Api-Version` as listed above.
   - **Request Body:** `JSON`
     - `ref` (Text): `main`
     - `inputs` (Dictionary):
       - `location` (Text): *Text from step 3*
       - `fuel_type` (Text): `regular`
       - `brand` (Text): `any`
5. *(Optional)* Add action **Show Notification**: `"Searching for cheapest regular gas near you..."`
6. Add to Home Screen for 1-tap execution. You will receive the ranked HTML email within ~15–30 seconds.

### Shortcut 2: "Find Gas – Custom" (Fuel Type & Brand Picker)

Lets you pick fuel grade, preferred brand(s), or enter a custom ZIP code before dispatching.

1. Create a new shortcut named **`Find Gas – Custom`**.
2. Add action **Get Current Location** and build the `lat,lon` **Text** string (same as Steps 2–3 above).
3. Add action **Choose from List** (Prompt: `"Select Fuel Type"`) with items:
   - `regular`
   - `midgrade`
   - `premium`
   - `diesel`
4. Add action **Choose from List** (Prompt: `"Preferred Brand"`) with items:
   - `any`
   - `Costco`
   - `Sam's Club`
   - `Shell`
   - `BP`
   - `Exxon`
   - `Mobil`
5. Add action **Get Contents of URL**:
   - **URL:** `https://api.github.com/repos/<OWNER>/<REPO>/actions/workflows/find_gas.yml/dispatches`
   - **Method:** `POST`
   - **Headers:** `Accept`, `Authorization`, and `X-GitHub-Api-Version` as listed above.
   - **Request Body:** `JSON`
     - `ref` (Text): `main`
     - `inputs` (Dictionary):
       - `location` (Text): *lat,lon Text from step 2*
       - `fuel_type` (Text): *Chosen Item from step 3*
       - `brand` (Text): *Chosen Item from step 4*
6. *(Optional)* Add **Show Notification**: `"Searching for [fuel_type] gas ([brand])..."`

> **Tip:** You can also trigger the workflow manually anytime from the **GitHub Mobile** app under **Actions → Find Cheapest Gas → Run workflow**, where you can override `gallons` and `mpg` as well.

---

## Local Testing & Verification

Create a virtual environment, install dependencies, and run the unit tests (all Scrappa API calls are mocked):

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m unittest test_gas_finder.py -v
```

# Gasbuddy
# Gasbuddy
# Gasbuddy
# Gasbuddy
# Gasbuddy
# Gasbuddy
