module _rsv_miter(input a, input b, output _rsv_bad);
  wire _rsv_g_y, _rsv_i_y;
  xor2 _rsv_gold(.a(a), .b(b), .y(_rsv_g_y));
  rs_impl _rsv_gate(.a(a), .b(b), .y(_rsv_i_y));
  assign _rsv_bad = (_rsv_g_y != _rsv_i_y);
endmodule
