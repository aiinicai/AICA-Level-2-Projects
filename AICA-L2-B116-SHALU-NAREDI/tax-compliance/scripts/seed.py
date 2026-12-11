"""Seed demo org, admin user, multiple clients, sample vendors, and statutes."""

import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for p in (
    ROOT,
    os.path.join(ROOT, "packages/core/src"),
    os.path.join(ROOT, "packages/msme/src"),
    os.path.join(ROOT, "packages/tds_recon/src"),
    os.path.join(ROOT, "packages/gst_rag/src"),
):
    sys.path.insert(0, p)

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from tax_core.auth import hash_password
from tax_core.config import get_settings
from tax_core.models import Client, Organization, User, UserRole
from tax_gst.models import StatuteChunk
from tax_gst.retrieval import DEFAULT_STATUTE_CORPUS
from tax_msme.models import MsmeCategory, Vendor


def main() -> None:
    settings = get_settings()
    if settings.app_env == "production":
        raise RuntimeError("Demo seed data is disabled when APP_ENV=production")
    engine = create_engine(settings.sync_database_url)
    with Session(engine) as session:
        org = session.scalar(select(Organization).where(Organization.slug == "demo"))
        if not org:
            org = Organization(name="Demo CA Firm", slug="demo")
            session.add(org)
            session.flush()
        user = session.scalar(select(User).where(User.email == "admin@demo.com"))
        if not user:
            user = User(
                org_id=org.id,
                email="admin@demo.com",
                hashed_password=hash_password("demo1234"),
                full_name="Demo Admin",
                role=UserRole.org_admin,
            )
            session.add(user)
        client = session.scalar(select(Client).where(Client.org_id == org.id, Client.name == "Acme Industries Pvt Ltd"))
        if not client:
            client = Client(
                org_id=org.id,
                name="Acme Industries Pvt Ltd",
                pan="AAAAA0000A",
                settings={
                    "msme_policy": "goods_15_services_45",
                    "default_threshold_days": 45,
                    "micro_threshold_days": 15,
                    "overdue_basis": "due_date",
                    "indicative_tax_rate": 0.309,
                },
            )
            session.add(client)
        session.flush()
        clients_by_name = {client.name: client}
        additional_clients = [
            {
                "name": "Bharat Components Pvt Ltd",
                "pan": "FGHJK1111F",
            },
            {
                "name": "Narmada Textiles Pvt Ltd",
                "pan": "JKLMN2222J",
            },
        ]
        for client_data in additional_clients:
            demo_client = session.scalar(
                select(Client).where(
                    Client.org_id == org.id,
                    Client.name == client_data["name"],
                )
            )
            if not demo_client:
                demo_client = Client(
                    org_id=org.id,
                    settings={
                        "msme_policy": "goods_15_services_45",
                        "default_threshold_days": 45,
                        "micro_threshold_days": 15,
                        "overdue_basis": "due_date",
                        "indicative_tax_rate": 0.309,
                    },
                    **client_data,
                )
                session.add(demo_client)
                session.flush()
            clients_by_name[demo_client.name] = demo_client

        demo_vendors = [
            {
                "name": "Micro Components Ltd",
                "pan": "BBBBB1111B",
                "gstin": "27BBBBB1111B1Z5",
                "category": MsmeCategory.micro,
                "is_msme": True,
                "udyam_number": "UDYAM-MH-12-0000001",
            },
            {
                "name": "Precision Tools Works",
                "pan": "CCCCC2222C",
                "gstin": "27CCCCC2222C1Z6",
                "category": MsmeCategory.small,
                "is_msme": True,
                "udyam_number": "UDYAM-MH-12-0000002",
            },
            {
                "name": "Eastern Packaging Industries",
                "pan": "DDDDD3333D",
                "gstin": "27DDDDD3333D1Z7",
                "category": MsmeCategory.small,
                "is_msme": True,
                "udyam_number": "UDYAM-MH-12-0000003",
            },
            {
                "name": "General Supplier",
                "pan": "EEEEE4444E",
                "gstin": "27EEEEE4444E1Z8",
                "category": MsmeCategory.unknown,
                "is_msme": False,
                "udyam_number": None,
            },
        ]
        for vendor_data in demo_vendors:
            existing_vendor = session.scalar(
                select(Vendor).where(
                    Vendor.org_id == org.id,
                    Vendor.client_id == client.id,
                    Vendor.pan == vendor_data["pan"],
                )
            )
            if not existing_vendor:
                session.add(
                    Vendor(
                        org_id=org.id,
                        client_id=client.id,
                        **vendor_data,
                    )
                )
        additional_demo_vendors = {
            "Bharat Components Pvt Ltd": [
                {
                    "name": "Saffron Industrial Fasteners",
                    "pan": "FGHJK5555F",
                    "gstin": "27FGHJK5555F1Z1",
                    "category": MsmeCategory.micro,
                    "is_msme": True,
                    "udyam_number": "UDYAM-GJ-05-0000101",
                },
                {
                    "name": "Deccan Packworks",
                    "pan": "KLMNO7777K",
                    "gstin": "27KLMNO7777K1Z2",
                    "category": MsmeCategory.small,
                    "is_msme": True,
                    "udyam_number": "UDYAM-GJ-05-0000102",
                },
                {
                    "name": "Northstar Office Supply",
                    "pan": "PQRST1234P",
                    "gstin": "27PQRST1234P1Z3",
                    "category": MsmeCategory.unknown,
                    "is_msme": False,
                    "udyam_number": None,
                },
            ],
            "Narmada Textiles Pvt Ltd": [
                {
                    "name": "Riverloom Textiles",
                    "pan": "LMNOP8888L",
                    "gstin": "24LMNOP8888L1Z4",
                    "category": MsmeCategory.micro,
                    "is_msme": True,
                    "udyam_number": "UDYAM-MP-23-0000201",
                },
                {
                    "name": "Narmada Dye House",
                    "pan": "MNOPQ9999M",
                    "gstin": "24MNOPQ9999M1Z5",
                    "category": MsmeCategory.small,
                    "is_msme": True,
                    "udyam_number": "UDYAM-MP-23-0000202",
                },
                {
                    "name": "General Logistics",
                    "pan": "NOPQR1234N",
                    "gstin": "24NOPQR1234N1Z6",
                    "category": MsmeCategory.unknown,
                    "is_msme": False,
                    "udyam_number": None,
                },
            ],
        }
        for client_name, vendor_rows in additional_demo_vendors.items():
            demo_client = clients_by_name[client_name]
            for vendor_data in vendor_rows:
                existing_vendor = session.scalar(
                    select(Vendor).where(
                        Vendor.org_id == org.id,
                        Vendor.client_id == demo_client.id,
                        Vendor.pan == vendor_data["pan"],
                    )
                )
                if not existing_vendor:
                    session.add(
                        Vendor(
                            org_id=org.id,
                            client_id=demo_client.id,
                            **vendor_data,
                        )
                    )
        if not session.scalars(select(StatuteChunk).limit(1)).first():
            for item in DEFAULT_STATUTE_CORPUS:
                session.add(StatuteChunk(**item))
        session.commit()
        print(
            "Seeded demo org, admin@demo.com / demo1234, clients:",
            ", ".join(clients_by_name),
        )


if __name__ == "__main__":
    main()