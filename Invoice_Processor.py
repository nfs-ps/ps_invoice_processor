
##final production code
#import Python libraries
import os
import openai
import sys
#import win32file
#import win32event
#import win32con
import time
import pdfminer
import json
import io
import pytesseract
from pytesseract import Output
import cv2
import pymupdf
import PyPDF2
import numpy as np
import re
import requests
import io
import fitz
from io import StringIO
from flask import Flask
from flask_restful import Resource, Api
from pdf2image import convert_from_path
from langchain.document_loaders import PyPDFLoader
from langchain.document_loaders import PyMuPDFLoader
from langchain.document_loaders import MathpixPDFLoader
from langchain.document_loaders import PDFMinerLoader
from langchain.document_loaders import PyPDFium2Loader
from langchain.document_loaders import UnstructuredPDFLoader
from langchain.document_loaders import UnstructuredFileLoader
from langchain.document_loaders import DirectoryLoader
from langchain.chains import RetrievalQA
from langchain.chat_models import ChatOpenAI
from langchain.document_loaders import CSVLoader
from langchain.document_loaders import TextLoader
from langchain.vectorstores import DocArrayInMemorySearch
from IPython.display import display, Markdown
from langchain.indexes import VectorstoreIndexCreator
from langchain.chat_models import ChatOpenAI
from langchain_community.embeddings import OpenAIEmbeddings
from langchain.embeddings import HuggingFaceEmbeddings
from langchain.llms import LlamaCpp
from langchain.callbacks.manager import CallbackManager
from langchain.callbacks.streaming_stdout import StreamingStdOutCallbackHandler
from pdfminer.pdfinterp import PDFResourceManager, PDFPageInterpreter
from pdfminer.pdfpage import PDFPage
from pdfminer.converter import TextConverter
from pdfminer.layout import LAParams
from pathlib import Path
from borb.pdf import Document
from borb.pdf import PDF
from borb.toolkit import SimpleTextExtraction
from langchain.text_splitter import CharacterTextSplitter
from langchain.schema.document import Document
from datetime import datetime
from dateutil import parser
from nltk import flatten
import smtplib
import traceback
from email.mime.text import MIMEText
from dateutil import parser
import re

#function to parse dates

def convert_date(date_str: str):
    try:
        dt = parser.parse(date_str, dayfirst=False, yearfirst=False)
        return dt.strftime('%m/%d/%Y')
    except Exception:
        return f"Could not parse date: {date_str}"


#Regular expressions (regex) functions to process text after it is pulled out with OCR

#regex for PO number
def extract_PO_number(text):
    # Define the regular expression pattern for a number with a hyphen in it
    pattern = r'\d{5}-\d{6}'#r'\b7\d{4}-\d{6}\b' #r'\d+-\d+'
    # Search for the pattern in the text
    matches = re.findall(pattern, text)
    # If a match is found, return it
    if matches:
        return matches
    else:
        return None
    
#regex for date

DATE_NUMERIC = re.compile(r'(?<!\d)(\d{1,2})/(\d{1,2})/(\d{2,4})(?!\d)')
DATE_LONG    = re.compile(r'\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+([1-9]|[12][0-9]|3[01]),\s+(\d{4})\b')
DATE_SHORT   = re.compile(r'\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+([1-9]|[12][0-9]|3[01]),\s+(\d{4})\b')

def extract_date(text: str):
    # Prefer numeric dates like 10/14/25 or 10/14/2025
    m = DATE_NUMERIC.search(text)
    if m:
        # Normalize to M/D/YY(YY) string for downstream parsing
        return f"{m.group(1)}/{m.group(2)}/{m.group(3)}"
    # Month name formats
    m = DATE_LONG.search(text)
    if m:
        return m.group(0)
    m = DATE_SHORT.search(text)
    if m:
        return m.group(0)
    return None


#invoice number
import re

def extract_invoice_number(text):
    # Define the regular expression pattern for a number with capital letters and optional hyphens
    pattern = r'[A-Z0-9]+(?:-[A-Z0-9]+)*'
    # Search for the pattern in the text
    match = re.search(pattern, text) 
    if match:
        return match.group()
    else:
        return None

#price
def extract_amount(text):
    # Define the regular expression pattern for dollar price with cents
    pattern = r'\$?[0-9,]+\.[0-9]{2}' #r'\$\d+\.\d{2}'  
    # Search for the pattern in the text
    match = re.search(pattern, text)
    # If a match is found, return it
    if match:
        return match.group()
    else:
        return None

#function to seperate and extract the last part of a string
def extract_last_text(text):
    # Split the string by spaces
    parts = text.split()
    
    # Return the last part if the split result is not empty
    if parts:
        return parts[-1]
    else:
        return None

#point the script to where tesseract is installed - adjust accordingly if this is moved
pytesseract.pytesseract.tesseract_cmd = r'C:\Users\noahs\AppData\Local\Programs\Tesseract-OCR\tesseract.exe' #r'C:\Users\noahs\Documents\Tesseract-OCR\tesseract.exe'

#function to determine whether a PDF contains text or is an image
def contains_text(path_to_pdf):# Path) -> bool:
    text = ""
    doc = fitz.open(path_to_pdf)
    for page in doc:
        text += page.get_text()
    # check whether the document is a valid PDF
    if doc is None:
        return False
    # check the length of the text
    return len(text) > 0

#function for converting PDF to text

def pdf2txt(inPDFfile): 
    inFile = open(inPDFfile, 'rb')
    resMgr = PDFResourceManager()
    retData = io.StringIO()
    TxtConverter = TextConverter(resMgr, retData, codec = 'utf-8', laparams = LAParams())
    interpreter = PDFPageInterpreter(resMgr, TxtConverter)
    
    for page in PDFPage.get_pages(inFile): 
        interpreter.process_page(page)
        
    txt = retData.getvalue()
    inFile.close()
    return txt

#function for splitting text for LLM use

def get_text_chunks_langchain(text):
    text_splitter = CharacterTextSplitter(chunk_size=20000, chunk_overlap=100)
    docs = [Document(page_content=x) for x in text_splitter.split_text(text)]
    return docs

#function for determining pdf length
def get_pdf_length(file_path):
    with open(file_path, 'rb') as pdf_file:
        pdf_reader = PyPDF2.PdfReader(pdf_file)
        num_pages = len(pdf_reader.pages)
        return num_pages

#function for reading PDFs
def llm_read(directory, filename):
    os.chdir(directory)
    pdf_file = filename # your file path
    if get_pdf_length(filename) < 5:
        if contains_text(pdf_file) == True and 'cid' not in pdf2txt(pdf_file):
            pages = get_text_chunks_langchain(pdf2txt(pdf_file))
            PO_number = extract_PO_number(pdf2txt(pdf_file))
        
        else:
            page = convert_from_path(pdf_file, poppler_path=r'C:\Users\noahs\Documents\Release-24.02.0-0\Release-24.02.0-0 - Copy\poppler-24.02.0\Library\bin', output_folder = directory, fmt = 'jpeg', paths_only = True)
            txt = ''
            l = 0
            while l < len(page):
                img = cv2.imread(page[l])
                txt = txt + pytesseract.image_to_string(img)
                os.remove(page[l])
                l += 1
            #d = open('img_to_txt.txt', "w")
           # d.write(txt)
            #loader = TextLoader("img_to_txt.txt")
            pages = get_text_chunks_langchain(txt) #loader.load()
            PO_number = extract_PO_number(txt)
    else:
        page = convert_from_path(pdf_file, poppler_path=r'C:\Users\noahs\Documents\Release-24.02.0-0\Release-24.02.0-0 - Copy\poppler-24.02.0\Library\bin', output_folder = directory, fmt = 'jpeg', paths_only = True)
        txt = ''
        img0 = cv2.imread(page[0])
        img1 = cv2.imread(page[len(page)-1])
        txt = txt + pytesseract.image_to_string(img0) + pytesseract.image_to_string(img1)
        #os.remove(page[0])
        #os.remove(page[len(page)-1])
        pages = get_text_chunks_langchain(txt) #loader.load()
        PO_number = extract_PO_number(txt)
        for file in os.listdir(directory):
            if file[-3:].lower() == 'jpg': os.remove(file)
  
#initializing variables and parameters for LLM
    embeddings = HuggingFaceEmbeddings()

    db = DocArrayInMemorySearch.from_documents(
    pages, 
    embeddings
    )

    retriever = db.as_retriever()

    qa_stuff = RetrievalQA.from_chain_type(
        llm=llm_gemma,
        chain_type="stuff", 
        retriever=retriever, 
        verbose=True,
    )

#queries to be passed to the LLM
    query_date = "What is the date of the invoice? Please return this in mm/dd/yyyy format. Do not provide additional context" 
    query_invnum =  "What is the invoice number or invoice NO? If these are letters alongside the digits please include them. Do not provide additional context or information."
    query_invamt = "What is the total amount of the invoice? Do not provide additional context or details."
    
#getting responses from LLM for queries
    response_date = qa_stuff.invoke(query_date)
    response_invnum = qa_stuff.invoke(query_invnum)
    response_invamt = qa_stuff.invoke(query_invamt)
    
    response_dict = {}
    response_list = []
    if PO_number is None:
        response_list.append(PO_number)
    else:
        response_list.append(list(set(PO_number)))#xtract_PO_number(response_PO['result'])))

    date_raw = extract_date(response_date['result'])
    if date_raw:
        response_list.append(convert_date(date_raw))
    else:
        response_list.append(None) 

    response_list.append(extract_last_text(response_invnum['result']))
    response_list.append(extract_amount(response_invamt['result']))
    
    response_dict[pdf_file] = response_list
    with open('results_' + filename[:-4] +'.json', 'w') as fp:
        json.dump(response_dict, fp)
    os.remove(filename)
        
        
callback_manager = CallbackManager([StreamingStdOutCallbackHandler()])

# Verbose is required to pass to the callback manager
#initializing LLM
llm_gemma = LlamaCpp(
    model_path=r"C:/Users/noahs/.cache/lm-studio/models/lmstudio-community/gemma-2-2b-it-GGUF/gemma-2-2b-it-Q4_K_M.gguf",
    temperature = 0.01,
    max_length = 2000, 
    top_p = 1,
    n_ctx = 20000,
    n_gpu_layers = -1,
    callback_manager=callback_manager,
    verbose=True,)

import os, time
path_to_watch = r'\\laa-app1\invoicepdf'
before = dict ([(f, None) for f in os.listdir (path_to_watch)])
while 1:
    time.sleep (10)
    after = dict ([(f, None) for f in os.listdir (path_to_watch)])
    added = [f for f in after]# if not f in before]
    removed = [f for f in before]# if not f in after]
    if added:
        for file in os.listdir(path_to_watch):
            if file[-3:].lower() == 'pdf': 
                try:
                    llm_read(path_to_watch, file)
                except Exception as e:
                    error_details = traceback.format_exc()
                    print("Error occurred:", error_details, file)
                    send_failure_email(error_details)
