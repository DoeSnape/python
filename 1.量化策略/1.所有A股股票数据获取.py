import baostock as bs
import pandas as pd
# 可选，用于显示进度条，若未安装可执行：pip install tqdm
from tqdm import tqdm

#### 1. 登陆Baostock系统 ####
lg = bs.login()
# 显示登陆返回信息
print('login respond error_code:' + lg.error_code)
print('login respond  error_msg:' + lg.error_msg)

#### 2. 获取所有股票的基本信息，再过滤出沪深A股 ####
# 注意：新版baostock的query_stock_basic仅支持code参数（空表示所有股票）
stock_rs = bs.query_stock_basic(code="")  # 移除所有多余参数
stock_data_list = []
while (stock_rs.error_code == '0') & stock_rs.next():
    stock_data_list.append(stock_rs.get_row_data())

# 构建股票基本信息DataFrame
stock_df = pd.DataFrame(stock_data_list, columns=stock_rs.fields)
# 打印字段名，方便排查（若字段名不符，可根据这里的输出调整）
print("股票基本信息字段：", stock_rs.fields)

#### 3. 过滤沪深A股（关键步骤：通过代码前缀筛选）####
# 沪市A股代码以sh.6开头，深市A股代码以sz.0、sz.3开头（创业板）、sz.6（科创板）
# 定义A股代码的筛选条件
def is_a_stock(code):
    # 沪市A股：sh.60XXXX、sh.68XXXX（科创板）
    if code.startswith(('sh.60', 'sh.68')):
        return True
    # 深市A股：sz.00XXXX（主板）、sz.30XXXX（创业板）、sz.68XXXX（科创板，极少）
    elif code.startswith(('sz.00', 'sz.30', 'sz.68')):
        return True
    return False

# 应用筛选条件，保留A股
stock_df['is_a_stock'] = stock_df['code'].apply(is_a_stock)
stock_df = stock_df[stock_df['is_a_stock'] == True].drop('is_a_stock', axis=1)

#### 4. 处理字段名兼容性（不同版本字段名可能不同）####
# 映射可能的字段名（根据实际打印的fields调整）
field_mapping = {
    'code': 'code',  # 股票代码（固定）
    'stock_name': 'stock_name' if 'stock_name' in stock_df.columns else ('name' if 'name' in stock_df.columns else stock_df.columns[1]),
    'ipoDate': 'ipoDate' if 'ipoDate' in stock_df.columns else ('listDate' if 'listDate' in stock_df.columns else stock_df.columns[2])
}

# 保留需要的列：代码、名称、上市日期
stock_df = stock_df[[field_mapping['code'], field_mapping['stock_name'], field_mapping['ipoDate']]]
# 重命名列，统一命名
stock_df.columns = ['code', '名称', '上市日期']

# 过滤掉未上市的股票（可选，根据目标日期过滤）
target_date = "2025-12-19"
stock_df = stock_df[stock_df['上市日期'] <= target_date]
# 重置索引（可选，方便遍历）
stock_df = stock_df.reset_index(drop=True)

#### 5. 定义需要获取的行情指标 ####
# 指标说明：
# date: 行情日期, code: 股票代码, close: 收盘价, amount: 成交额,
# adjustflag: 复权标志, peTTM: 滚动市盈率, pbMRQ: 市净率(最新季度),
# tradestatus: 交易状态(1正常交易 0停牌), isST: 是否ST股(1是 0否)
fields = "date,code,close,amount,adjustflag,peTTM,pbMRQ,tradestatus,isST"

#### 6. 遍历股票代码，获取单日行情数据 ####
result_data = []
# 遍历股票列表（使用tqdm显示进度条）
for index, row in tqdm(stock_df.iterrows(), total=stock_df.shape[0], desc="获取股票数据"):
    stock_code = row['code']
    # 获取目标日期的单日K线数据（frequency="d"表示日线）
    rs = bs.query_history_k_data_plus(
        code=stock_code,
        fields=fields,
        start_date=target_date,
        end_date=target_date,
        frequency="d",
        adjustflag="2"
    )
    # 处理数据返回结果
    if rs.error_code == '0':
        row_data = rs.get_row_data()
        if row_data:  # 确保有数据（停牌股票可能无数据）
            # 合并基本信息和行情数据
            result_row = [
                row_data[0],  # date 行情日期
                row['名称'],   # 股票名称
                row_data[1],  # code 股票代码
                row['上市日期'],# 上市日期
                row_data[7],  # tradestatus 交易状态
                row_data[2],  # close 收盘价
                row_data[3],  # amount 成交额
                row_data[4],  # adjustflag 复权标志
                row_data[5],  # peTTM 滚动市盈率
                row_data[6],  # pbMRQ 市净率
                row_data[8]   # isST 是否ST股
            ]
            result_data.append(result_row)

#### 7. 构建结果DataFrame并输出 ####
# 定义结果列名
result_columns = [
    "date", "名称", "code", "上市日期", "tradestatus",
    "close", "amount", "adjustflag", "peTTM", "pbMRQ", "isST"
]
result_df = pd.DataFrame(result_data, columns=result_columns)

# 保存到CSV文件（解决中文乱码问题）
result_df.to_csv("D:\\A股数据_20251219.csv", index=False, encoding="utf-8-sig")
print(f"\n共获取{len(result_df)}只A股数据，前10行如下：")
print(result_df.head(10))

#### 8. 登出系统 ####
bs.logout()