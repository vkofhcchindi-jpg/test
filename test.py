import csv


    def generate_daily_report(self, output_path: str = "rpt.csv") -> None:
        """
        Generate CSV report for the most recent completed day (yesterday),
        using up to the previous 5 days as reference.
        Columns:
        A: Time Interval (HH:MM-HH:MM)
        B: Slot Index
        C-G: Motion counts for last up-to-5 reference days (older->left, newer->right; blanks if fewer than 5)
        H: Sum (C..G)
        I: Mean (C..G)
        J: StdDev (C..G)  [sample std]
        K: Yesterday's motion count
        L: Z = (K - Mean) / Std  [Std floored at 0.5 for Z only]
        """
        # Get up to 6 files: <=5 refs + yesterday
        date_files = self.m_tsDbMgr.getDateToFileTupleList(maxNumFiles=6)
        if not date_files:
            logging.warning("No DB files found; skipping report generation.")
            return

        # Ascending by date (per TsDbMgr). The last one is 'yesterday'
        if len(date_files) == 1:
            # No reference days; still produce a one-day report
            ref_pairs: List[Tuple[datetime, str]] = []
            yday_pair: Tuple[datetime, str] = date_files[-1]
        else:
            yday_pair = date_files[-1]
            ref_pairs = date_files[:-1][-5:]  # up to 5 prior days

        # Labels for C..G from reference dates (older->left, newer->right)
        ref_labels = [d.strftime("%Y-%m-%d") for d, _ in ref_pairs]
        # Pad to exactly 5 columns (left-pad blanks if fewer)
        while len(ref_labels) < 5:
            ref_labels.insert(0, "")

        # Build slots for (refs + yesterday) and populate counts from DB files
        all_pairs = ref_pairs + [yday_pair]
        all_dates = [d for d, _ in all_pairs]
        dateSlotArrayList = self.m_slotMgr.prepareDateSlotArrayListForDateList(all_dates)
        self.m_tsDbMgr.populateReferenceDateSlotArrayList(all_pairs, dateSlotArrayList)
    
        if not dateSlotArrayList:
            logging.warning("No slot arrays produced; skipping report.")
            return

        # Yesterday is last in dateSlotArrayList
        yday_idx = len(dateSlotArrayList) - 1
        yday_date = yday_pair[0]
        yday_slots: List[SlotRecord] = dateSlotArrayList[yday_idx][1]
        if not yday_slots:
            logging.warning("Yesterday has zero slots; skipping report.")
            return

        # Header
        header = [
            "Time Interval",              # A
            "Slot Index",                 # B
            *(f"Ref {lbl}" if lbl else "Ref" for lbl in ref_labels),  # C..G
            "Sum (Ref)",                  # H
            "Mean (Ref)",                 # I
            "StdDev (Ref)",               # J
            yday_date.strftime("%Y-%m-%d"),  # K (label is yesterday's date)
            "Z = (K-Mean)/Std"           # L
        ]

        rows: List[List] = []
        ref_count = len(ref_pairs)  # <= 5
        
        for i in range(len(yday_slots)):
            # Interval from yesterday's slot bounds
            s = yday_slots[i]
            interval = f"{s.beginDateTimeObj.strftime('%H:%M')}-{s.endDateTimeObj.strftime('%H:%M')}"

            # Reference counts (keep chronological order consistent with ref_pairs)
            ref_counts_raw: List[int] = []
            for ref_day_idx in range(ref_count):
                ref_slot = dateSlotArrayList[ref_day_idx][1][i]
                ref_counts_raw.append(int(ref_slot.motionDetectedCounter))

            # Stats over available refs
            if ref_counts_raw:
                ref_sum = sum(ref_counts_raw)
                ref_mean = ref_sum / len(ref_counts_raw)
                if len(ref_counts_raw) > 1:
                    var = sum((c - ref_mean) ** 2 for c in ref_counts_raw) / (len(ref_counts_raw) - 1)
                    ref_std = math.sqrt(var)
                else:
                    ref_std = 0.0
            else:
                ref_sum = 0
                ref_mean = 0.0
                ref_std = 0.0

            # Yesterday (K)
            x_yday = int(s.motionDetectedCounter)

            # Z (with std floor ONLY for Z)
            std_eff = ref_std if ref_std > 0 else 0.5
            z = (x_yday - ref_mean) / std_eff

            # Exactly 5 reference columns (C..G): left-pad blanks if fewer
            padded_ref_counts = [""] * (5 - len(ref_counts_raw)) + ref_counts_raw

            rows.append([
                interval,            # A
                i,                   # B
                *padded_ref_counts,  # C..G
                ref_sum,             # H
                round(ref_mean, 3),  # I
                round(ref_std, 3),   # J
                x_yday,              # K
                round(z, 3)          # L
            ])

        try:
            with open(output_path, "w", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(header)
                writer.writerows(rows)
            logging.info("Wrote report to %s", output_path)
        except Exception as e:
            logging.exception("Failed to write report %s: %s", output_path, e)






        try:
            # Determine yesterday's date (the day that just finished)
            yday_date = datetime.now().date().replace(day=datetime.now().day - 1)
            # Generate dated report before rolling over
            report_filename = f"./db/rpt.{yday_date.strftime('%Y%m%d')}.csv"
            logging.info(f"Generating report for {yday_date} -> {report_filename}")
            self.generate_daily_report(output_path=report_filename)
        
        except Exception as e:
            logging.exception("generate_daily_report failed: %s", e)

        #  Roll to the new day
