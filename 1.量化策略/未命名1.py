import tushare as ts
import pandas as pd

# 1. 设置Tushare的token（替换成你自己的token）
# 注：需要先在Tushare官网注册并获取token，地址：https://tushare.pro/
ts.set_token('39ba58358a1ab6edc768e0e8e4a2713a647e7aab4980c71d3ce81fce')
pro = ts.pro_api()

# 2. 获取沪深300成分股列表
# ts_code：股票代码，con_date：纳入日期，out_date：剔除日期
hs300_stocks = pro.index_weight(index_code='000300.SH', start_date='', end_date='')
# 只保留成分股代码列，去重（避免重复数据）
hs300_codes = hs300_stocks['con_code'].drop_duplicates().tolist()

# 3. 获取所有正常上市股票的基础信息（包含行业）
# fields指定需要的字段：代码、名称、行业等
stock_basic = pro.stock_basic(
    exchange='',
    list_status='L',  # L表示上市状态
    fields='ts_code,symbol,name,area,industry,list_date'
)

# 4. 筛选出沪深300成分股的行业信息
# 按股票代码匹配，只保留沪深300成分股的数据
hs300_industry = stock_basic[stock_basic['ts_code'].isin(hs300_codes)]

# 5. 数据整理与输出
# 重置索引，方便查看
hs300_industry = hs300_industry.reset_index(drop=True)
# 打印前10行预览
print("沪深300成分股行业信息（前10行）：")
print(hs300_industry.head(10))

# 可选：保存到CSV文件
hs300_industry.to_csv('沪深300成分股行业信息.csv', encoding='utf-8-sig', index=False)
print("\n数据已保存到「沪深300成分股行业信息.csv」文件")