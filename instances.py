from flask import Flask
import telebot
import config

app = Flask(__name__)
bot = telebot.TeleBot(config.BOT_TOKEN)
