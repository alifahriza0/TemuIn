"""Perhitungan daftar yang tidak bergantung pada Pygame."""

def batas_daftar(total, kapasitas, offset):
    """(awal, akhir eksklusif, offset maksimum) untuk viewport saat ini."""
    total = max(0, total)
    kapasitas = max(1, kapasitas)
    maksimum = max(0, total-kapasitas)
    awal = max(0, min(offset, maksimum))
    return awal, min(total, awal+kapasitas), maksimum
