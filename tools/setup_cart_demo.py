"""Seed a NEW empty database; refuses any database containing Users."""
import os,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from sqlalchemy import create_engine,text
from sqlalchemy.engine import URL
from werkzeug.security import generate_password_hash
from tools.setup_sellers import execute_sql,ROOT

def seed(engine):
    with engine.begin() as c:
        if c.execute(text("SELECT to_regclass(current_schema() || '.users')")).scalar():
            raise RuntimeError('Database is not empty. No changes made.')
        for name in ('create.sql','carts_schema.sql','sellers_schema.sql','final_features.sql'):
            execute_sql(c,ROOT/'db'/name)
        for uid,email,first,last,balance in [(1,'buyer.demo@example.com','Grace','Shen',500),(2,'seller.one@example.com','Morgan','Market',0),(3,'seller.two@example.com','Taylor','Goods',0),(4,'low.balance@example.com','Alex','Buyer',1)]:
            c.execute(text('''INSERT INTO Users(id,email,password,firstname,lastname,address,balance) VALUES(:id,:email,:password,:first,:last,'316 Campus Drive, Durham, NC 27708',:balance)'''),dict(id=uid,email=email,password=generate_password_hash('FinalDemo2026!'),first=first,last=last,balance=balance))
        products=[('Ceramic Everyday Mug','18.00',True),('Linen Market Tote','24.00',True),('Oak Desk Organizer','36.00',True),('Softcover Daily Journal','12.00',True),('Amber Reading Light','48.00',True),('Cotton Throw Blanket','64.00',True),('Travel Water Bottle','28.00',True),('Weekend Coffee Set','42.00',False),('Minimal Wall Clock','32.00',True)]
        for pid,(name,price,available) in enumerate(products,1):
            c.execute(text('INSERT INTO Products(id,name,price,available) VALUES(:id,:name,:price,:available)'),dict(id=pid,name=name,price=price,available=available))
            c.execute(text('INSERT INTO Inventory(seller_id,product_id,quantity) VALUES(2,:p,:q)'),dict(p=pid,q=0 if pid==8 else 12))
            if pid in (1,2,3):
                c.execute(text('INSERT INTO Inventory(seller_id,product_id,quantity) VALUES(3,:p,8)'),dict(p=pid))
        for table in ('users','products'):
            c.execute(text(f"SELECT setval('{table}_id_seq',(SELECT max(id) FROM {table}),true)"))
        c.execute(text('INSERT INTO CartItems(buyer_id,product_id,seller_id,quantity) VALUES(1,1,2,2),(1,2,3,1),(1,4,2,1)'))
    print('Demo ready. Development-only password: FinalDemo2026!')

if __name__=='__main__':
    engine=create_engine(URL.create('postgresql+psycopg2',username=os.environ['DB_USER'],password=os.environ.get('DB_PASSWORD',''),host=os.environ['DB_HOST'],port=int(os.environ['DB_PORT']),database=os.environ['DB_NAME']))
    seed(engine)
