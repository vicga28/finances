"""Punt d'entrada offline per al prototip financer."""
from app_next.data.demo import load_demo_payment_movements, load_demo_transactions
from app_next.ui import render


render(load_demo_transactions(), load_demo_payment_movements())
