"""Fetches local gas prices via Scrappa, ranks by True Net Cost, and emails results."""

from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import math
import os
import smtplib
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote_plus
import requests

from config import (
    BRAND_REWARDS,
    DEFAULT_CARD_CASHBACK_PCT,
    DEFAULT_FUEL_TYPE,
    DEFAULT_GALLONS,
    DEFAULT_MPG,
    FUEL_TYPE_IDS,
    TOP_N_STATIONS,
)

SCRAPPA_URL = "https://scrappa.co/api/gasbuddy/stations"


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculates great-circle distance in miles between two GPS points."""
    r = 3958.8
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def parse_lat_lon(location: str) -> Optional[Tuple[float, float]]:
    """Checks if `location` is a 'lat,lon' string from an iOS Shortcut."""
    parts = [p.strip() for p in location.split(",")]
    if len(parts) == 2:
        try:
            return float(parts[0]), float(parts[1])
        except ValueError:
            return None
    return None


def fetch_stations(api_key: str, location: str, fuel_type: str) -> List[Dict[str, Any]]:
    """Calls Scrappa's GasBuddy API and returns the raw list of stations."""
    fuel_id = FUEL_TYPE_IDS.get(fuel_type.lower(), 1)
    headers = {"Accept": "application/json", "X-API-KEY": api_key}
    params = {"search": location.strip(), "fuel": fuel_id}

    resp = requests.get(SCRAPPA_URL, headers=headers, params=params, timeout=20)
    resp.raise_for_status()
    payload = resp.json()

    if not payload.get("success", True):
        raise RuntimeError(f"Scrappa API error: {payload}")

    return payload.get("data", {}).get("stations", {}).get("results", [])


def extract_price(station: Dict[str, Any], fuel_type: str) -> Tuple[Optional[float], str]:
    """Extracts the matching fuel price and posted timestamp from a station object."""
    target = fuel_type.lower()
    for p in station.get("prices", []):
        product = str(p.get("fuelProduct", "")).lower()
        if target in product:
            price_val = p.get("credit") or p.get("price") or p.get("cash")
            if isinstance(price_val, dict):
                price_val = price_val.get("price")
            if price_val is not None:
                return float(price_val), str(p.get("postedTime", ""))
    return None, ""


def extract_address(station: Dict[str, Any]) -> str:
    """Formats station address cleanly regardless of nested dict or string format."""
    addr = station.get("address", "")
    if isinstance(addr, dict):
        line1 = addr.get("line1", "")
        city = addr.get("locality") or addr.get("city", "")
        state = addr.get("region") or addr.get("state", "")
        return ", ".join(part for part in [line1, city, state] if part)
    return str(addr)


def calculate_rewards(brand_name: str, price: float, gallons: float) -> float:
    """Computes total dollar savings from brand loyalty or credit card cashback."""
    name_lower = brand_name.lower()
    for key, rule in BRAND_REWARDS.items():
        if key in name_lower:
            pct_savings = (price * gallons) * rule["pct"]
            flat_savings = gallons * rule["cents_per_gal"]
            return pct_savings + flat_savings
    return (price * gallons) * DEFAULT_CARD_CASHBACK_PCT


def rank_stations(
    raw_stations: List[Dict[str, Any]],
    user_coords: Optional[Tuple[float, float]],
    fuel_type: str,
    preferred_brand: str,
    gallons: float,
    mpg: float,
) -> List[Dict[str, Any]]:
    """Filters stations and ranks them by True Net Cost (Price + Detour - Rewards)."""
    brand_filter = preferred_brand.strip().lower()
    ranked: List[Dict[str, Any]] = []

    for st in raw_stations:
        name = st.get("name", "Unknown Station")
        if brand_filter and brand_filter != "any":
            allowed = [b.strip() for b in brand_filter.split(",") if b.strip()]
            if not any(b in name.lower() for b in allowed):
                continue

        price, posted_time = extract_price(st, fuel_type)
        if price is None or price <= 0:
            continue

        distance = st.get("distance")
        if distance is None and user_coords:
            st_lat = st.get("latitude") or st.get("lat")
            st_lon = st.get("longitude") or st.get("lng") or st.get("lon")
            if st_lat is not None and st_lon is not None:
                distance = haversine_miles(
                    user_coords[0], user_coords[1], float(st_lat), float(st_lon)
                )
        distance_miles = float(distance) if distance is not None else 0.0

        fillup_cost = gallons * price
        detour_cost = ((2.0 * distance_miles) / mpg) * price
        rewards = calculate_rewards(name, price, gallons)
        net_cost = fillup_cost + detour_cost - rewards

        address = extract_address(st)
        maps_query = quote_plus(f"{name} {address}")
        maps_url = f"https://www.google.com/maps/search/?api=1&query={maps_query}"

        ranked.append(
            {
                "name": name,
                "address": address,
                "price": price,
                "distance": distance_miles,
                "detour_cost": detour_cost,
                "rewards": rewards,
                "net_cost": net_cost,
                "posted_time": posted_time[:16].replace("T", " "),
                "maps_url": maps_url,
            }
        )

    ranked.sort(key=lambda x: x["net_cost"])
    return ranked[:TOP_N_STATIONS]


def build_email_html(
    stations: List[Dict[str, Any]],
    location: str,
    fuel_type: str,
    gallons: float,
    mpg: float,
) -> str:
    """Generates a clean, mobile-friendly HTML email with 1-tap Google Maps links."""
    if not stations:
        return (
            f"<h3>No matching gas stations found for '{location}' ({fuel_type}).</h3>"
            "<p>Try broadening your brand filter or checking your location format.</p>"
        )

    best = stations[0]
    rows_html = ""
    for idx, s in enumerate(stations, start=1):
        bg = "#ecfdf5" if idx == 1 else "#ffffff"
        rows_html += f"""
        <tr style="background:{bg}; border-bottom:1px solid #e2e8f0;">
            <td style="padding:10px;">
                <strong>#{idx} {s['name']}</strong><br>
                <span style="font-size:12px; color:#475569;">{s['address']}</span><br>
                <a href="{s['maps_url']}" style="font-size:12px; color:#2563eb; text-decoration:none;">
                    Open in Google Maps &rarr;
                </a>
            </td>
            <td style="padding:10px; text-align:right; font-weight:bold;">${s['price']:.2f}</td>
            <td style="padding:10px; text-align:right;">{s['distance']:.1f} mi</td>
            <td style="padding:10px; text-align:right; color:#059669;">-${s['rewards']:.2f}</td>
            <td style="padding:10px; text-align:right; font-weight:bold;">${s['net_cost']:.2f}</td>
        </tr>
        """

    return f"""
    <div style="font-family: -apple-system, BlinkMacSystemFont, sans-serif; max-width:600px; margin:auto;">
        <h2 style="margin-bottom:4px;">Best Gas Near You ({fuel_type.title()})</h2>
        <p style="color:#64748b; margin-top:0; font-size:13px;">
            Location: {location} &bull; {gallons:.0f} gal fill-up &bull; {mpg:.0f} MPG
        </p>

        <div style="background:#0f172a; color:white; padding:14px; border-radius:8px; margin-bottom:16px;">
            <div style="font-size:12px; color:#94a3b8; text-transform:uppercase;">#1 Recommended Stop</div>
            <div style="font-size:18px; font-weight:bold; margin:4px 0;">{best['name']} — ${best['price']:.2f}/gal</div>
            <div style="font-size:13px; color:#cbd5e1;">
                Net Cost: <strong>${best['net_cost']:.2f}</strong>
                (Detour: +${best['detour_cost']:.2f} &bull; Rewards: -${best['rewards']:.2f})
            </div>
            <div style="margin-top:8px;">
                <a href="{best['maps_url']}" style="background:#10b981; color:#0f172a; padding:6px 12px; border-radius:5px; text-decoration:none; font-weight:bold; font-size:13px;">
                    Navigate Now
                </a>
            </div>
        </div>

        <table style="width:100%; border-collapse:collapse; font-size:13px;">
            <thead>
                <tr style="background:#f1f5f9; text-align:left;">
                    <th style="padding:8px;">Station</th>
                    <th style="padding:8px; text-align:right;">Price</th>
                    <th style="padding:8px; text-align:right;">Dist</th>
                    <th style="padding:8px; text-align:right;">Rewards</th>
                    <th style="padding:8px; text-align:right;">Net Cost</th>
                </tr>
            </thead>
            <tbody>{rows_html}</tbody>
        </table>
    </div>
    """


def send_email(subject: str, html_body: str) -> None:
    """Sends the HTML report via Gmail SMTP."""
    sender = os.environ.get("GMAIL_ADDRESS", "").strip()
    app_password = "".join(os.environ.get("GMAIL_APP_PASSWORD", "").split())
    recipient = os.environ.get("RECIPIENT_EMAIL", "").strip() or sender

    if not sender or not app_password:
        raise ValueError(
            "Missing GMAIL_ADDRESS or GMAIL_APP_PASSWORD environment variable."
        )

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = recipient
    msg.attach(MIMEText(html_body, "html"))

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as server:
            server.login(sender, app_password)
            server.sendmail(sender, recipient, msg.as_string())
    except smtplib.SMTPServerDisconnected:
        with smtplib.SMTP("smtp.gmail.com", 587, timeout=20) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(sender, app_password)
            server.sendmail(sender, recipient, msg.as_string())


def main() -> None:
    api_key = os.environ["SCRAPPA_API_KEY"]
    location = os.environ.get("INPUT_LOCATION", "60173")
    fuel_type = os.environ.get("INPUT_FUEL_TYPE", DEFAULT_FUEL_TYPE) or DEFAULT_FUEL_TYPE
    brand = os.environ.get("INPUT_BRAND", "any") or "any"
    gallons = float(os.environ.get("INPUT_GALLONS") or DEFAULT_GALLONS)
    mpg = float(os.environ.get("INPUT_MPG") or DEFAULT_MPG)

    user_coords = parse_lat_lon(location)
    raw_stations = fetch_stations(api_key, location, fuel_type)
    ranked = rank_stations(raw_stations, user_coords, fuel_type, brand, gallons, mpg)

    html = build_email_html(ranked, location, fuel_type, gallons, mpg)
    top_label = f"${ranked[0]['price']:.2f} at {ranked[0]['name']}" if ranked else "No Results"
    send_email(f"Gas Optimizer ({fuel_type.title()}): {top_label}", html)
    print(f"Email sent successfully! Top result: {top_label}")


if __name__ == "__main__":
    main()

