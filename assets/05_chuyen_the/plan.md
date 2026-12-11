/cas Your automation script now inside bluestack with port 5556
There stages references 00_3_stage.png
- Stage 1:
    - Reference 01_7_battle, 00_in_battle_bo_qua, 00_in_battle_tiep_tuc,
    - Click "NV 1"
    - 7 battle each will need
    - CLick "Nhảy qua" then click "Tiếp tục"
- Stage 2
    - Reference 02_in_battle_fight, 00_in_battle_bo_qua, 00_in_battle_tiep_tuc
    - Click "Trở lại" after finish stage 1
    - Click "NV 2"
    - Click "Fight"
    - Click "Nhảy qua" then click "Tiếp tục"
- Stage 3
    - Reference 03_di, 00_in_battle_bo_qua, 00_in_battle_tiep_tuc
    - Loop 3 times
    - Click "NV 3"
    - Click "Đi"
    - Click "Nhảy qua" then click "Tiếp tục"

Estimate the interval yourself by live watching game loading and progressive build up the script and test on the opening emulator which already setup pre-condition to be able to proceed with this process

For stage 1 is 7 battle you need to click "Trở lại" after finish all

- stage 1 is 7 battle you need to click "Trở lại" after finish all
- stage 2 you will come to main screen contain 3 stage
- stage 3 also like stage 2

The delay between click to enter a fight to a fight start is about 10s delay. This apply to
- 7 battle in stage 1
- Click fight in stange 2
- Click "Đi" to stage 3

- Implement on stage 2
  - Another argument 
  - If this argument appear 
  - Click "Trận hình" on 02_in_battle_fight screen.png
  - Click "Thay đổi" reference 02_tran_hinh.png
  - Click the card right next to "Bỏ trống"  reference 02_card_replace.png
  - Click the green button to go back Then delay for 8second 
  - Proceed the flow with click "fight"

IN stage 3 each time we have to click on stage 3 card before click "Đi" button 

stage 4
- Click "Auto thêm" Reference 04_chuyen_the.png
- As you can see five item 04_5_item.png
- Click on first item to deselect it five time to deselect all interval 1
- Then click on that placeholder first item again which will open 04_list_item.png 

- Recursive this step 4 times
    - An argument specify the page and item from left to right top to bottom 1 -> 8 that need to be selected 
    - You will need to swipe 
    - For this page item logic and swipte logic reference cs_bulk_buy and bulk_buy script about its logic 
- After done you will have 04_after_selected.png
- Click "Tách trang bị" delay 15s
- Click "Xác nhận" reference 04_xac_nhan.png

the page behavior we only select 1 item so just specify the page (number of swipe) and the location of the only 1 item select then this screen will be redirect back to 04 _after_select.png screen so the argument should be loc equal page(number of swipe) and its number of items

You have to select 4 items corresponding to four placeholder then proceed to "Tách trang bị" reference 04_after_select
4 times select the same location do not change argument behavior

Update the flow on click "Thay đổi" you need to click on the item grid grid 3x3 from left to right top to bottom the default selected location is the third item you need to select the first item then click "Thay đổi" interval between these two will be 500 ms

the flow doesnt include stage 4 end after stage 3 finisih
default argument for stage4-loc is 1=8

Update this script with flag --default
default stage2-formation will be true 
default location will be 1=8
if default missing it will prompt 2 question about t/f for formation, location for stage 4 