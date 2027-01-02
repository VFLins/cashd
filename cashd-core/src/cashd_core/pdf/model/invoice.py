from datetime import datetime
from pathlib import Path
from typing import ClassVar

from reportlab.lib.units import mm
from reportlab.platypus import Flowable, Paragraph, SimpleDocTemplate, Spacer, Table

from cashd_core.conf import CompanyAddress, CompanyContact, CompanyName, ConfigRepo
from cashd_core.data import DB, CustomerRepo
from cashd_core.fmt import FmtCurrency
from cashd_core.pdf.model.base import IMG_LOGO_SPACED_TRB, DocumentMeta, StyleSheet


def InvoiceMeta(name: str, document_dir: Path) -> DocumentMeta:
    size = (int(72 * mm), int(160 * mm))
    margin = (0, 1 * mm, 0, 0)
    return DocumentMeta(size=size, margin=margin, name=name, document_dir=document_dir)


class _Document:
    style = StyleSheet()
    buffer: ClassVar[list[Flowable]] = []

    def __init__(self, name: str, document_dir: Path, db: DB, cfg: ConfigRepo):
        self.filepath = document_dir / name
        self.cfg = cfg
        self.db = db
        self.meta = InvoiceMeta(name=name, document_dir=document_dir)
        self.doc = SimpleDocTemplate(
            str(self.filepath),
            title=self.meta.name,
            pagesize=self.meta.size,
            topMargin=self.meta.margin[0],
            rightMargin=self.meta.margin[1],
            bottomMargin=self.meta.margin[2],
            leftMargin=self.meta.margin[3],
        )
        self._write_header()
        self._write_content()
        self._write_footer()

    def _write_header(self):
        s = self.style
        now = datetime.now().strftime("%d/%m/%Y %H:%M:%S")

        # Cashd
        self.buffer.append(
            Paragraph(
                f"<img src={IMG_LOGO_SPACED_TRB} width='28' height='28' valign='middle'/><b>Cashd</b>",
                s.L_BRAND,
            )
        )
        self.buffer.append(Spacer(1, 6 * mm))
        # Store info
        company_name = self.cfg.get(CompanyName)
        if company_name:
            self.buffer.append(Paragraph(f"<b>{company_name}</b>".upper(), s.L_PARA))
            company_address = self.cfg.get(CompanyAddress)
            if company_address:
                self.buffer.append(Paragraph(f"{company_address}", s.L_PARA))
            company_contact = self.cfg.get(CompanyContact)
            if company_contact:
                self.buffer.append(Paragraph(f"{company_contact}", s.L_PARA))
            self.buffer.append(Spacer(1, 6 * mm))
        # Timestamp
        self.buffer.append(Paragraph(f"Data de emissão: {now}", s.L_PARA))
        self.buffer.append(Spacer(1, 6 * mm))

    def _write_content(self):
        pass

    def _write_footer(self):
        s = self.style
        self.buffer.append(Spacer(1, 6 * mm))
        self.buffer.append(Paragraph(("_" * 26), s.C_PARA))
        self.buffer.append(Spacer(1, 2 * mm))
        self.buffer.append(Paragraph("Obrigado pela preferência!", s.C_PARA))

    def render(self):
        self.doc.build(self.buffer)
        print(f"PDF gerado com sucesso: {self.filepath}")

    def launch_file(self):
        self.meta.open_file()


class CustomerTransactions(_Document):
    def __init__(self, customer_id: int, document_dir: Path, db: DB, cfg: ConfigRepo):
        self.customer_repo = CustomerRepo(db.engine)
        self.customer = self.customer_repo.get(row_id=customer_id)
        now = datetime.now().strftime("%Y-%m-%d_%H-%M-%S.%f")
        super().__init__(
            name=f"{now}_LastTransactions_{self.customer.Id}",
            document_dir=document_dir,
            db=db,
            cfg=cfg,
        )

    def _write_content(self):
        s = self.style
        cid = self.customer.Id
        # get first 10 transactions (most recent)
        transactions = self.customer_repo.transactions(customer_id=cid)
        transactions.reverse()  # set most recent last
        content_width = self.meta.size[0] - self.meta.margin[1] - self.meta.margin[3]
        col_widths = [content_width * 0.50, content_width * 0.5]

        # table header
        head_data = [
            [
                Paragraph("<b>Data</b>", s.L_BOLD),
                Paragraph("<b>Valor (R$)</b>", s.R_BOLD),
            ]
        ]
        table_head = Table(head_data, colWidths=col_widths)

        # table body
        transac_data = [
            [
                Paragraph(tr["DataTransac"].strftime("%d/%m/%Y"), s.L_PARA),
                Paragraph(tr["FmtValor"], s.R_PARA),
            ]
            for tr in transactions
        ]
        table_body = Table(transac_data, colWidths=col_widths)

        self.buffer.append(
            Paragraph(f"Últimas {len(transactions)} transações de", s.L_PARA)
        )
        self.buffer.append(
            Paragraph(f"{cid}, {self.customer.get_fullname()}", s.L_BOLD)
        )
        self.buffer.append(Spacer(1, 2 * mm))
        self.buffer.append(table_head)
        self.buffer.append(table_body)
        self.buffer.append(Spacer(1, 2 * mm))
        self.buffer.append(Paragraph("Saldo no momento da emissão", s.R_PARA))
        balance = self.customer_repo.balance(cid)
        self.buffer.append(
            Paragraph(f"R$ {FmtCurrency(cents=balance).display_value}", s.R_HEADING)
        )
