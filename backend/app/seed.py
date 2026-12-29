"""Creates tables and seeds the content that used to be hard-coded in the Angular templates."""
import logging
import secrets

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from .config import get_settings
from .db import Base, SessionLocal, engine
from .models import Job, Product, Service, SiteSetting, Testimonial, User
from .security import hash_password

log = logging.getLogger("ajes.seed")

DEFAULT_SETTINGS = {
    "company_name": "AJ Enterprise Solutions",
    "tagline": "Innovating for a better tomorrow",
    "hero_title": "Professional Technology Assistance",
    "hero_subtitle": ("We make technology accessible — custom software, ready-to-use business products and "
                      "dependable support for growing organisations."),
    "about_intro": ("We are passionate about harnessing the power of technology to drive innovation and "
                    "transform businesses for the future. As a leading software and maintenance company, we "
                    "specialize in creating cutting-edge solutions that cater to the unique needs of our clients."),
    "mission": ("To provide jobs, technology and prepare for tomorrow to the nation eco-system along with "
                "achieving business vision and becoming a profitable business."),
    "vision": ("To change the way we think about saving time, effort and cost through innovation and "
               "business-friendly software solutions for our trusted clients."),
    "address": "Golden Town, Hosur, Hubballi – 580021, Karnataka, India",
    "phone": "+91 86607 67137",
    "email": "info@aajes.com",
    "whatsapp": "918660767137",
    "map_embed_query": "Hosur, Hubballi, Karnataka 580021",
    "hiring_banner": "Python, React and Android developers, and Network Engineers",
    "stat_years": "3+",
    "stat_products": "11",
    "stat_clients": "25+",
    "stat_support": "24x7",
    "linkedin": "",
    "facebook": "",
    "instagram": "",
    "youtube": "",
}

SERVICES = [
    ("Custom Software Development", "code",
     "Tailor-made software — from web applications to mobile apps — designed to streamline your processes and "
     "enhance efficiency."),
    ("Software Maintenance & Support", "gear",
     "Ongoing support and maintenance by skilled professionals to keep your systems running smoothly for years."),
    ("Digital Transformation", "globe",
     "We help businesses embrace digital transformation by implementing modern technologies and strategies."),
    ("Emerging Technologies", "chip",
     "Stay ahead with our expertise in AI, machine learning, IoT and blockchain."),
    ("Cloud & DevOps", "cloud",
     "Deployment, hosting, backups and monitoring on cloud or on-premise Linux servers, with CI/CD pipelines."),
    ("Network & Security", "shield",
     "Firewalls, Wi-Fi access control and security hardening to keep your business network safe."),
]

# name, slug, image, short, long, features, industries
PRODUCTS = [
    ("Human Resource Management", "hrms", "hrm.webp",
     "Centralise HR — employee records, payroll, attendance and performance in one place.",
     "A Human Resource Management System (HRMS) centralises HR tasks. It handles employee data, automates payroll, "
     "manages recruitment, tracks time and attendance, and supports performance management. It also helps with "
     "training, benefits administration and compliance, with analytics for informed decisions.",
     "Employee master & documents\nPayroll with statutory deductions\nAttendance, shifts & leave\n"
     "Recruitment pipeline\nPerformance reviews\nReports & analytics",
     "Manufacturing, IT, Retail, Education"),
    ("Education Management", "education-management", "education.webp",
     "Admissions, attendance, grading and parent communication for schools and colleges.",
     "An Education Management System streamlines academic processes: enrolment, grading, scheduling and "
     "attendance. Teachers manage coursework and assessments, while students and parents use portals for "
     "communication and progress monitoring.",
     "Admissions & enrolment\nTimetable & attendance\nExams, grading & report cards\nFee collection\n"
     "Parent & student portal",
     "Schools, Colleges, Coaching centres"),
    ("Cafeteria Management", "cafeteria-management", "cafeteria.webp",
     "Menu, orders, inventory and billing for canteens and cafeterias.",
     "A Cafeteria Management System automates inventory control, menu planning, order processing and billing — "
     "reducing waste, improving cost control and giving staff and customers fast, organised service.",
     "Menu planning\nOrder & token system\nInventory & wastage\nBilling & wallet / coupons\nSales reports",
     "Corporate canteens, Hostels, Hospitals"),
    ("Asset Management", "asset-management", "asset.webp",
     "Track every asset — location, lifecycle, maintenance and depreciation.",
     "An Asset Management System helps organisations track and manage their assets: lifecycle, maintenance, "
     "depreciation and location. It improves resource allocation, reduces downtime and keeps financial reporting "
     "accurate.",
     "Asset register with QR tags\nAllocation & transfers\nPreventive maintenance\nDepreciation\nAudit reports",
     "Enterprises, Hospitals, Institutions"),
    ("Visitor Management", "visitor-management", "visitor.webp",
     "Digital visitor sign-in, badges, approvals and tracking for secure premises.",
     "A Visitor Management System records visitor information, issues badges and automates sign-in. It improves "
     "security, speeds up guest registration and keeps visitor logs for compliance and safety.",
     "Pre-registration & QR passes\nPhoto capture & ID\nHost approval alerts\nCheck-in / check-out\n"
     "Blacklist & reports",
     "Offices, Factories, Gated communities"),
    ("Jewellery Management", "jewellery-management", "jewellery.webp",
     "Inventory, sales, repairs and customer records for jewellery stores.",
     "A Jewellery Management System tracks items, sales, repairs and customer data — giving stores tools for "
     "inventory control, sales tracking and customer relationship management.",
     "Tag-wise stock with weight & purity\nBilling with GST\nOld gold exchange\nRepairs & orders\nCustomer CRM",
     "Jewellery retailers, Wholesalers"),
    ("Customer Relationship Management", "crm", "crm.webp",
     "Leads, customers, sales and follow-ups in one dashboard.",
     "A CRM centralises customer data and streamlines interactions. It tracks customer information, sales and "
     "marketing activity so teams communicate better and close more business.",
     "Lead capture & pipeline\nFollow-up reminders\nQuotations & orders\nCampaigns\nSales dashboards",
     "Sales teams, Distributors, Services"),
    ("Industry Automation", "industry-automation", "industry-automation.webp",
     "Sensors, control systems and software that automate industrial processes.",
     "An Industry Automation System automates and optimises industrial processes across manufacturing, logistics "
     "and energy — combining sensors, robotics and control systems with smart software.",
     "PLC / SCADA integration\nIoT sensor monitoring\nProduction tracking\nAlerts & dashboards\nOEE reports",
     "Manufacturing, Logistics, Energy"),
    ("Hospital Management", "hospital-management", "hospital.webp",
     "Patients, appointments, billing and hospital operations — streamlined.",
     "A Hospital Management System manages patient data, appointments, billing and hospital operations. It "
     "streamlines administration and resource allocation, improves care quality and reduces errors.",
     "OPD / IPD registration\nAppointments\nBilling & insurance\nPharmacy & lab\nMIS reports",
     "Hospitals, Clinics, Diagnostic centres"),
    ("Logistics & Inventory Management", "logistics-inventory-management", "lims.webp",
     "Stock, warehouses, purchasing, dispatch and shipment tracking — with barcode and QR.",
     "The Logistics and Inventory Management System (LIMS) runs your complete supply chain in one place: "
     "purchase indents and RFQs, material receipt with attached documents, multi-warehouse stock, batch and "
     "serial tracking, dispatch and delivery tracking with carrier integration. Barcode and QR labels speed up "
     "every movement, while GST quotations and tax invoices, alerts and management dashboards give you control "
     "over costs and stock levels.",
     "Multi-warehouse stock with bin locations\nBarcode & QR labelling and scanning\nBatch, serial & expiry tracking\n"
     "Purchase indents, RFQs & purchase orders\nMaterial receipt with document attachments\n"
     "Dispatch, shipment & carrier tracking\nGST quotations & tax invoices\nReorder alerts & notifications\n"
     "Management dashboards & reports",
     "Manufacturing, Logistics, Distributors, Retail"),
    ("EstateFlow – Real Estate Operations", "estateflow", "estateflow.webp",
     "Projects, plots, bookings, payments and customers for real estate developers.",
     "EstateFlow manages real estate operations end to end: projects and layouts, plot and unit inventory, "
     "customer enquiries and site visits, bookings (including multiple plots per customer), payment schedules "
     "and receipts, and approvals. Customers and field staff get a mobile app, while SMS, WhatsApp and email "
     "keep everyone informed and management dashboards show sales and collections at a glance.",
     "Projects, layouts & plot inventory\nLead, enquiry & site-visit tracking\nBookings with multiple plots per customer\n"
     "Payment schedules, receipts & dues\nRole-based approvals\nSMS, WhatsApp & email notifications\n"
     "Mobile app for staff and customers\nOffers & discounts banner\nManagement dashboards & reports",
     "Real estate developers, Builders, Property dealers"),
]

JOBS = [
    ("software-engineer-python", "Software Engineer – Python / FastAPI", "1–3 years",
     "Python, FastAPI, PostgreSQL, Linux"),
    ("frontend-developer-react", "Frontend Developer – React", "1–3 years", "JavaScript, React, HTML, CSS"),
    ("android-developer", "Android Developer", "1–3 years", "Kotlin, Java, Android SDK, REST"),
    ("team-leader", "Team Leader", "5+ years", "Architecture, Code review, Mentoring, Agile"),
]

NETWORK_ENGINEER = dict(
    slug="network-engineer", title="Network Engineer", department="Infrastructure", experience="1–3 years",
    skills="TCP/IP, Subnetting, VLANs, STP, OSPF, NAT, Firewalls, VPN, Wi-Fi, DNS/DHCP, Linux, Cisco CLI, "
           "Wireshark, CCNA",
    description=(
        "We are looking for a Network Engineer to design, deploy and support network infrastructure for our "
        "clients in and around Hubballi.\n\n"
        "Responsibilities\n"
        "• Install, configure and maintain switches, routers, firewalls and Wi-Fi access points\n"
        "• Plan IP addressing and subnetting; configure VLANs, STP and inter-VLAN routing\n"
        "• Configure static routing, OSPF and NAT\n"
        "• Set up firewall rules, ACLs and site-to-site / remote-access VPNs\n"
        "• Manage DNS and DHCP services\n"
        "• Monitor network health and troubleshoot connectivity and performance issues\n"
        "• Document network designs and changes\n\n"
        "Required skills\n"
        "• TCP/IP fundamentals and subnetting\n"
        "• Switching: VLANs, STP\n"
        "• Routing: static, OSPF, NAT\n"
        "• Firewalls, ACLs and VPN\n"
        "• Wi-Fi deployment and troubleshooting\n"
        "• DNS / DHCP\n"
        "• Linux and Cisco CLI\n"
        "• Troubleshooting tools: ping, traceroute, Wireshark\n"
        "• Network monitoring tools\n\n"
        "Qualification\n"
        "• CCNA or equivalent certification (or CCNA-level knowledge)\n"
        "• Diploma / B.E. / B.Tech in Electronics, Computer Science or a related field"))


def seed_admin(db: Session) -> None:
    if db.scalar(select(User.id).limit(1)):
        return
    s = get_settings()
    pw = s.admin_password or secrets.token_urlsafe(12)
    db.add(User(username=s.admin_username, email=s.admin_email, full_name="Administrator",
                password_hash=hash_password(pw), role="admin"))
    if not s.admin_password:
        msg = f"Created admin user '{s.admin_username}' with generated password: {pw}  (change it after login)"
        log.warning(msg)
        print("\n" + "=" * 80 + "\n" + msg + "\n" + "=" * 80 + "\n", flush=True)


def seed_content(db: Session) -> None:
    existing = {k for (k,) in db.execute(select(SiteSetting.key))}
    for k, v in DEFAULT_SETTINGS.items():
        if k not in existing:
            db.add(SiteSetting(key=k, value=v))

    if not db.scalar(select(Service.id).limit(1)):
        for i, (t, icon, d) in enumerate(SERVICES):
            db.add(Service(title=t, icon=icon, description=d, sort_order=i))

    # Add newly introduced products to existing installations without replacing edits.
    existing_products = set(db.scalars(select(Product.slug)))
    next_order = (db.scalar(select(func.max(Product.sort_order))) or 0) + 1
    added_products = 0
    for name, slug, img, short, desc, feats, ind in PRODUCTS:
        if slug in existing_products:
            continue
        db.add(Product(name=name, slug=slug, image=f"/assets/img/products/{img}", short_desc=short,
                       description=desc, features=feats, industries=ind, sort_order=next_order))
        next_order += 1
        added_products += 1
    if added_products and existing_products:
        stat = db.get(SiteSetting, "stat_products")
        if stat and stat.value.isdigit():
            stat.value = str(db.scalar(select(func.count()).select_from(Product).where(Product.is_active)) + added_products)

    if not db.scalar(select(Job.id).limit(1)):
        for slug, title, exp, skills in JOBS:
            db.add(Job(slug=slug, title=title, experience=exp, skills=skills,
                       description=f"We are looking for a {title} to join our team in Hubballi. You will design, "
                                   f"build and maintain software products used by our clients.\n\n"
                                   f"Skills: {skills}."))
        db.add(Job(**NETWORK_ENGINEER))

    if not db.scalar(select(Testimonial.id).limit(1)):
        db.add(Testimonial(name="Sample Client", company="Replace from Admin → Testimonials",
                           quote="AJ Enterprise Solutions delivered our software on time and supports us "
                                 "promptly. Replace this sample with a real client quote.",
                           rating=5, is_active=False))


def init_db() -> None:
    """Create tables and seed. A Postgres advisory lock stops several gunicorn
    workers from initialising a fresh database at the same time."""
    with engine.connect() as lock_conn:
        is_pg = lock_conn.dialect.name == "postgresql"
        if is_pg:
            lock_conn.execute(text("SELECT pg_advisory_lock(729473)"))
        try:
            Base.metadata.create_all(engine)
            with SessionLocal() as db:
                seed_admin(db)
                seed_content(db)
                db.commit()
        finally:
            if is_pg:
                lock_conn.execute(text("SELECT pg_advisory_unlock(729473)"))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    init_db()
    print("Database initialised.")
