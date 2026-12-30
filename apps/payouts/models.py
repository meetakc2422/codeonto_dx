from django.db import models


class PayoutCycle(models.Model):
    """One payout from a platform to one store for one period. The collector fills it and, once the payout is paid,
    downloads its orders and checks the sums. expected_payout, discrepancy and issues stay empty until then."""

    outlet = models.ForeignKey("outlets.BrandOutlet", on_delete=models.CASCADE, related_name="payout_cycles")
    platform = models.ForeignKey("masters.Platform", on_delete=models.PROTECT, related_name="+", db_column="platform")
    start_date = models.DateField()
    end_date = models.DateField()
    payout_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=30, blank=True, help_text="As the platform words it, e.g. PAID, TO BE PAID")
    utr = models.CharField(max_length=255, blank=True)
    net_payout = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    order_count = models.PositiveIntegerField(default=0)
    delivered_orders = models.PositiveIntegerField(default=0)
    rejected_orders = models.PositiveIntegerField(default=0)
    breakdown = models.JSONField(default=list, help_text="The platform's own payout statement: [{id, label, value, items: [{label, value}]}]")
    orders_total = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True, help_text="Sum of the orders' payouts")
    adjustments = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True, help_text="Ads, Hyperpure and other items not tied to an order")
    expected_payout = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    discrepancy = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True, help_text="net_payout minus expected_payout")
    commissionable_total = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    service_fee_total = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    issues = models.JSONField(default=list, help_text="Problem codes found when checking this cycle")
    new_columns = models.JSONField(default=list, db_default=[], help_text="Columns in the platform's report that none of the layouts seen so far has; their values are kept in each order's extra")
    reconciled_at = models.DateTimeField(null=True, blank=True)
    fetched_at = models.DateTimeField()

    class Meta:
        db_table = "payout_cycles"
        ordering = ["-end_date", "outlet_id"]
        constraints = [models.UniqueConstraint(fields=["outlet", "platform", "start_date", "end_date"], name="uniq_payout_cycle")]
        indexes = [models.Index(fields=["end_date"]), models.Index(fields=["outlet", "end_date"])]

    def __str__(self):
        return f"{self.outlet} {self.start_date} to {self.end_date}"


class PayoutMonth(models.Model):
    """Zomato's own statement for one outlet over a calendar month, counted by order date as its Payouts page does.
    Saved as Zomato gives it, never worked out from our cycles. The current month runs to end_date."""

    outlet = models.ForeignKey("outlets.BrandOutlet", on_delete=models.CASCADE, related_name="payout_months")
    res_id = models.CharField(max_length=40)
    month = models.DateField(help_text="First day of the month")
    end_date = models.DateField(help_text="Last day the figure covers")
    net_payout = models.DecimalField(max_digits=14, decimal_places=2)
    order_count = models.PositiveIntegerField(default=0)
    delivered_orders = models.PositiveIntegerField(default=0)
    rejected_orders = models.PositiveIntegerField(default=0)
    breakdown = models.JSONField(default=list)
    final = models.BooleanField(default=False, help_text="The month's payouts are all made: not read again")
    fetched_at = models.DateTimeField()

    class Meta:
        db_table = "payout_months"
        constraints = [models.UniqueConstraint(fields=["outlet", "month"], name="uniq_payout_month")]


class PayoutOrder(models.Model):
    """One order in a payout cycle, from the platform's order-level report. Customer ids are deliberately not kept."""

    cycle = models.ForeignKey(PayoutCycle, on_delete=models.CASCADE, related_name="orders")
    order_id = models.CharField(max_length=100)
    order_date = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=30, blank=True)
    payment_mode = models.CharField(max_length=30, blank=True)
    discount_construct = models.TextField(blank=True)
    subtotal = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    packaging_charge = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    restaurant_discount = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    gst_collected = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    net_order_value = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    commissionable_value = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    commissionable_gst = models.DecimalField(max_digits=12, decimal_places=4, default=0, db_default=0, help_text="The part of the commissionable value that is customer GST (Zomato's newer report; 0 for most outlets)")
    base_fee_pct = models.DecimalField(max_digits=7, decimal_places=4, default=0, help_text="The contract rate, before any distance fee")
    service_fee_pct = models.DecimalField(max_digits=7, decimal_places=4, default=0, help_text="Base rate plus any distance fee")
    service_fee = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    payment_fee = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    fees_total = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    government_charges = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    other_deductions = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    net_deductions = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    net_additions = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    payout = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    settlement_status = models.CharField(max_length=30, blank=True)
    settlement_date = models.DateField(null=True, blank=True)
    bank_utr = models.CharField(max_length=255, blank=True)
    unsettled_amount = models.DecimalField(max_digits=12, decimal_places=4, default=0)
    issues = models.JSONField(default=list)
    extra = models.JSONField(default=dict, db_default={}, blank=True, help_text="Every report column we do not map, heading -> value, so a column the platform adds is never lost")

    class Meta:
        db_table = "payout_orders"
        ordering = ["order_date", "order_id"]
        constraints = [models.UniqueConstraint(fields=["cycle", "order_id"], name="uniq_payout_order")]

    def __str__(self):
        return f"{self.order_id} ({self.cycle})"


class PayoutLineType(models.Model):
    """A line seen on the platforms' payout statements (section + item label). Lines we haven't reviewed yet are shown
    as "new deduction types" so a new fee, ad product or adjustment never slips into the numbers unnoticed.
    kind says what it is once reviewed: part of the orders, ad spend, or another deduction not tied to orders."""

    KINDS = [("order", "Part of the orders"), ("ad", "Ad spend"), ("deduction", "Other deduction")]

    platform = models.CharField(max_length=20)
    section = models.CharField(max_length=80)
    label = models.CharField(max_length=255, help_text="Item label with digits replaced by #, so dated labels count as one")
    kind = models.CharField(max_length=20, choices=KINDS, blank=True)
    reviewed = models.BooleanField(default=False)
    first_seen = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "payout_line_types"
        constraints = [models.UniqueConstraint(fields=["platform", "section", "label"], name="uniq_payout_line_type")]

    def __str__(self):
        return f"{self.platform} · {self.section} · {self.label}"


class DiningPayoutTransaction(models.Model):
    """One line of Zomato's consolidated dining payout report (the "Transactions summary" sheet): a bill, its
    commission and what Zomato owes the outlet, with the settlement status and bank reference once paid."""

    res_id = models.CharField(max_length=32)
    outlet = models.ForeignKey("outlets.BrandOutlet", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    transaction_id = models.CharField(max_length=100)
    occurred_at = models.DateTimeField(null=True, blank=True)
    transaction_type = models.CharField(max_length=100, blank=True)
    kind = models.CharField(max_length=50, blank=True)
    bill_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    cover_charge = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    discount_type = models.CharField(max_length=100, blank=True)
    instant_discount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    promo_share = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    commissionable_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    commission_pct = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    commission_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    tax_on_commission = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    tips = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    adjustment_type = models.CharField(max_length=100, blank=True)
    adjustment = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    net_receivable = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    settlement_status = models.CharField(max_length=50, blank=True)
    settlement_date = models.DateField(null=True, blank=True)
    utr_number = models.CharField(max_length=100, blank=True)
    remarks = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "dining_payout_transactions"
        # one bill number can have several lines: a sale and its refund, or a booking and a walk-in payment of the same table
        constraints = [models.UniqueConstraint(fields=["transaction_id", "res_id", "kind", "transaction_type", "occurred_at"], name="uniq_dining_payout_line")]
        indexes = [models.Index(fields=["res_id", "occurred_at"]), models.Index(fields=["outlet", "settlement_status"])]


class DiningReportRead(models.Model):
    """A day of one Zomato id whose dining bills were all read from the emailed report (collector zomato.dining_payouts), so a day without
    bills is known to be a day without sales, not a day that was never read."""

    res_id = models.CharField(max_length=32)
    day = models.DateField()
    read_at = models.DateTimeField()

    class Meta:
        db_table = "dining_report_reads"
        constraints = [models.UniqueConstraint(fields=["res_id", "day"], name="uniq_dining_report_read")]


class DiningAdLine(models.Model):
    """One line of the dining report's "Additions & deductions" sheet: an ad charge (deduction) or credit (addition) on a
    campaign and order, with its settlement status."""

    res_id = models.CharField(max_length=32)
    outlet = models.ForeignKey("outlets.BrandOutlet", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    kind = models.CharField(max_length=12)  # ADDITION | DEDUCTION
    campaign_id = models.CharField(max_length=40, blank=True)
    order_id = models.CharField(max_length=255, blank=True)  # some of Zomato's ad ids run past 60 characters
    line_date = models.DateField(null=True, blank=True)
    settlement_status = models.CharField(max_length=50, blank=True)
    utr_number = models.CharField(max_length=100, blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "dining_ad_lines"
        constraints = [models.UniqueConstraint(fields=["res_id", "kind", "campaign_id", "order_id", "line_date", "amount"], name="uniq_dining_ad_line")]
        indexes = [models.Index(fields=["res_id", "line_date"]), models.Index(fields=["campaign_id"])]


class DiningPayoutCycle(models.Model):
    """One dining payout of one Zomato id, from the partner site's payout APIs (collector zomato.dining_cycles).
    Kept apart from DiningPayoutTransaction, which comes from the emailed Excel report."""

    res_id = models.CharField(max_length=32)
    outlet = models.ForeignKey("outlets.BrandOutlet", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    payout_date = models.DateField()
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=40, blank=True)
    is_estimated = models.BooleanField(default=False)
    payout_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    gross_total = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    utr_number = models.CharField(max_length=100, blank=True)
    order_count = models.IntegerField(default=0)
    ads_net = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    other_net = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    difference = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True,
                                     help_text="Payout minus (orders' net revenue + ads + other lines); near 0 when everything was read")
    complete = models.BooleanField(default=False, help_text="All orders were returned and the sums match")
    raw = models.JSONField(default=dict, blank=True, help_text="The cycle row and statement summary as Zomato sent them")
    breakdown = models.JSONField(default=list, db_default=[], blank=True,
                                 help_text="Zomato's Payout Details panel: [{type, label, value, tone, items: [{type, label, value}]}]")
    fetched_at = models.DateTimeField()

    class Meta:
        db_table = "dining_payout_cycles"
        constraints = [models.UniqueConstraint(fields=["res_id", "payout_date"], name="uniq_dining_cycle")]
        indexes = [models.Index(fields=["outlet", "payout_date"])]

    def __str__(self):
        return f"{self.res_id} {self.payout_date}"


class DiningCycleOrder(models.Model):
    """One transaction of a dining payout cycle."""

    cycle = models.ForeignKey(DiningPayoutCycle, on_delete=models.CASCADE, related_name="orders")
    transaction_id = models.CharField(max_length=100)
    order_date = models.DateField(null=True, blank=True)
    transaction_type = models.CharField(max_length=100, blank=True)
    bill_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    commissionable_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    commission_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    net_revenue = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    raw = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "dining_cycle_orders"
        indexes = [models.Index(fields=["transaction_id"])]


class DiningCycleAdjustment(models.Model):
    """One ad or other addition / deduction line of a dining payout cycle."""

    cycle = models.ForeignKey(DiningPayoutCycle, on_delete=models.CASCADE, related_name="adjustments")
    section = models.CharField(max_length=10)  # ads | other
    kind = models.CharField(max_length=40, blank=True)  # ADDITION | DEDUCTION
    details = models.CharField(max_length=200, blank=True)  # on other lines, e.g. ADVANCE_REVERSE
    campaign_id = models.CharField(max_length=40, blank=True)
    order_id = models.CharField(max_length=255, blank=True)  # some of Zomato's ad ids run past 60 characters
    line_date = models.DateField(null=True, blank=True)
    utr_number = models.CharField(max_length=100, blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    raw = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "dining_cycle_adjustments"



class AdBudget(models.Model):
    """What a store means to spend on ads in a Monday-to-Sunday week, per platform. It stays until changed; no row, no alert."""

    outlet = models.ForeignKey("outlets.BrandOutlet", on_delete=models.CASCADE, related_name="ad_budgets")
    platform = models.ForeignKey("masters.Platform", on_delete=models.PROTECT, related_name="+", db_column="platform")
    weekly_amount = models.DecimalField(max_digits=12, decimal_places=2)
    updated_by = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "ad_budgets"
        constraints = [models.UniqueConstraint(fields=["outlet", "platform"], name="uniq_ad_budget")]


class AdBudgetHistory(models.Model):
    """The budget that applied from a week (its Monday) onwards, so past weeks are judged against what was set then.
    One row per week it changed; an empty amount means the budget was removed."""

    outlet = models.ForeignKey("outlets.BrandOutlet", on_delete=models.CASCADE, related_name="+")
    platform = models.ForeignKey("masters.Platform", on_delete=models.PROTECT, related_name="+", db_column="platform")
    week_start = models.DateField()
    weekly_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    updated_by = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "ad_budget_history"
        constraints = [models.UniqueConstraint(fields=["outlet", "platform", "week_start"], name="uniq_ad_budget_week")]
